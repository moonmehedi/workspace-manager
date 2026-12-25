// Workspace Bridge: a tiny GNOME Shell extension.
//
// Wayland does not let normal programs look at other programs' windows, but
// GNOME Shell itself can. This extension runs inside the Shell and offers a few
// D-Bus calls (bus name org.wsm.Bridge) that the `workspace` command uses:
//   ListWindows()    -> JSON text describing every normal window
//   Close(id)        -> politely asks that window to close (like clicking the X)
//   Apply(id, json)  -> restore monitor, position, size, desktop and state
//   Raise(id)        -> bring a window to the front and focus it
//   Ping()           -> "ok"
// It never reads window contents, and it never sends anything anywhere.
import Gio from 'gi://Gio';
import Meta from 'gi://Meta';
import Shell from 'gi://Shell';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';

const XML = `
<node>
  <interface name="org.wsm.Bridge">
    <method name="Ping"><arg type="s" direction="out" name="r"/></method>
    <method name="ListWindows"><arg type="s" direction="out" name="json"/></method>
    <method name="Close"><arg type="s" direction="in" name="id"/><arg type="b" direction="out" name="ok"/></method>
    <method name="Raise"><arg type="s" direction="in" name="id"/><arg type="b" direction="out" name="ok"/></method>
    <method name="Apply">
      <arg type="s" direction="in" name="id"/>
      <arg type="s" direction="in" name="json"/>
      <arg type="b" direction="out" name="ok"/>
    </method>
  </interface>
</node>`;

// GNOME changes small parts of its API between releases. Each step runs on its
// own so that one missing function never blocks the others.
function attempt(what, fn, fallback = null) {
    try {
        return fn();
    } catch (e) {
        console.warn(`workspace-bridge: ${what}: ${e.message}`);
        return fallback;
    }
}

function allWindows() {
    return global.get_window_actors()          // bottom-to-top stacking order
        .map(a => a.meta_window)
        .filter(w => w.get_window_type() === Meta.WindowType.NORMAL && !w.is_skip_taskbar() &&
            // Floating panels and dialogs belong to their main window.
            !w.get_transient_for());
}

function findWindow(id) {
    return allWindows().find(w => String(w.get_id()) === id) ?? null;
}

function isMaximized(w) {
    return typeof w.is_maximized === 'function' ? w.is_maximized() : w.get_maximized() !== 0;
}

// Monitors are remembered by connector name ("HDMI-1"), because index numbers
// change when a screen is plugged in or out.
function listMonitors() {
    const names = new Map();
    attempt('monitor names', () => {
        for (const lm of global.backend.get_monitor_manager().get_logical_monitors())
            names.set(lm.get_number(), lm.get_monitors()[0]?.get_connector() ?? '');
    });
    const out = [];
    for (let i = 0; i < global.display.get_n_monitors(); i++) {
        const r = global.display.get_monitor_geometry(i);
        out.push({index: i, connector: names.get(i) ?? '', x: r.x, y: r.y, width: r.width, height: r.height});
    }
    return out;
}

function chooseMonitor(monitors, saved) {
    return monitors.find(m => saved?.connector && m.connector === saved.connector) ??
        monitors.find(m => saved && m.x === saved.x && m.y === saved.y && m.width === saved.width) ??
        monitors[global.display.get_primary_monitor()] ?? monitors[0];
}

const clamp = (v, lo, hi) => Math.max(lo, Math.min(v, Math.max(lo, hi)));

class Bridge {
    Ping() {
        return 'ok';
    }

    ListWindows() {
        const tracker = Shell.WindowTracker.get_default();
        const monitors = listMonitors();
        const focused = global.display.get_focus_window();
        return JSON.stringify(allWindows().map((w, z) => {
            const r = w.get_frame_rect();
            const app = attempt('app lookup', () => tracker.get_window_app(w));
            return {
                id: String(w.get_id()),
                title: w.get_title() ?? '',
                wm_class: w.get_wm_class() ?? '',
                app_id: w.get_gtk_application_id() ?? w.get_sandboxed_app_id?.() ?? '',
                desktop_id: app && !app.is_window_backed() ? app.get_id() : '',
                app_name: app?.get_name() ?? '',
                pid: w.get_pid(),
                x: r.x, y: r.y, width: r.width, height: r.height,
                workspace: w.is_on_all_workspaces() ? -1 : w.get_workspace()?.index() ?? 0,
                monitor: monitors[w.get_monitor()] ?? null,
                maximized: attempt('maximized', () => isMaximized(w), false),
                fullscreen: w.is_fullscreen(),
                minimized: w.minimized,
                focused: w === focused,
                stacking: z,
            };
        }));
    }

    Close(id) {
        const w = findWindow(id);
        w?.delete(global.get_current_time());     // polite, like the X button
        return w !== null;
    }

    Raise(id) {
        const w = findWindow(id);
        w?.activate(global.get_current_time());
        return w !== null;
    }

    Apply(id, json) {
        const w = findWindow(id);
        if (!w)
            return false;
        const g = JSON.parse(json);
        const manager = global.workspace_manager;

        attempt('unmaximize', () => {
            if (isMaximized(w))
                w.unmaximize();
        });
        attempt('desktop', () => {
            // -1 means "on every desktop", which is also how GNOME reports windows
            // on secondary monitors. Nothing to restore in that case.
            if (!(g.workspace >= 0) || w.get_workspace()?.index() === g.workspace)
                return;
            while (manager.get_n_workspaces() <= g.workspace && manager.get_n_workspaces() < 12)
                manager.append_new_workspace(false, global.get_current_time());
            w.change_workspace(manager.get_workspace_by_index(g.workspace));
        });
        attempt('position', () => {
            const target = chooseMonitor(listMonitors(), g.monitor);
            if (w.get_monitor() !== target.index)
                w.move_to_monitor(target.index);
            if (g.maximized || g.fullscreen || !(g.width > 0) || !(g.height > 0))
                return;
            // Keep the offset inside the monitor, and keep the window on screen even
            // if this monitor is smaller than the one it was saved on.
            const from = g.monitor ?? target;
            // On a different screen, also stay clear of its top bar and dock.
            const moved = target.connector !== from.connector;
            const area = moved ? w.get_work_area_for_monitor(target.index) : target;
            const width = Math.min(g.width, area.width), height = Math.min(g.height, area.height);
            const x = clamp(target.x + g.x - from.x, area.x, area.x + area.width - width);
            const y = clamp(target.y + g.y - from.y, area.y, area.y + area.height - height);
            w.move_resize_frame(true, x, y, width, height);
        });
        attempt('state', () => {
            if (g.maximized)
                w.maximize.length ? w.maximize(Meta.MaximizeFlags.BOTH) : w.maximize();
            if (g.fullscreen)
                w.make_fullscreen();
            if (g.minimized)
                w.minimize();
        });
        return true;
    }
}

export default class WorkspaceBridge extends Extension {
    enable() {
        this._dbus = Gio.DBusExportedObject.wrapJSObject(XML, new Bridge());
        this._dbus.export(Gio.DBus.session, '/org/wsm/Bridge');
        this._owner = Gio.bus_own_name_on_connection(
            Gio.DBus.session, 'org.wsm.Bridge', Gio.BusNameOwnerFlags.REPLACE, null, null);
    }

    disable() {
        if (this._owner)
            Gio.bus_unown_name(this._owner);
        this._owner = null;
        this._dbus?.unexport();
        this._dbus = null;
    }
}
