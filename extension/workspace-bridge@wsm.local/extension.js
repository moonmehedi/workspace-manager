// Workspace Bridge: a tiny GNOME Shell extension.
//
// Wayland does not let normal programs look at other programs' windows, but
// GNOME Shell itself can. This extension runs inside the Shell and offers four
// D-Bus calls (bus name org.wsm.Bridge) that the `workspace` command uses:
//   ListWindows() -> JSON text describing every normal window
//   Close(id)     -> politely asks that window to close (like clicking the X)
//   Place(id, x, y, w, h, workspaceIndex, maximized) -> move/resize/send to desktop
//   Ping()        -> "ok"
import Gio from 'gi://Gio';
import Meta from 'gi://Meta';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';

const XML = `
<node>
  <interface name="org.wsm.Bridge">
    <method name="Ping"><arg type="s" direction="out" name="r"/></method>
    <method name="ListWindows"><arg type="s" direction="out" name="json"/></method>
    <method name="Close"><arg type="s" direction="in" name="id"/><arg type="b" direction="out" name="ok"/></method>
    <method name="Place">
      <arg type="s" direction="in" name="id"/>
      <arg type="i" direction="in" name="x"/><arg type="i" direction="in" name="y"/>
      <arg type="i" direction="in" name="w"/><arg type="i" direction="in" name="h"/>
      <arg type="i" direction="in" name="workspace"/>
      <arg type="b" direction="in" name="maximized"/>
      <arg type="b" direction="out" name="ok"/>
    </method>
  </interface>
</node>`;

function allWindows() {
    return global.get_window_actors()
        .map(a => a.meta_window)
        .filter(w => w.get_window_type() === Meta.WindowType.NORMAL && !w.is_skip_taskbar());
}

function findWindow(id) {
    return allWindows().find(w => String(w.get_id()) === id) ?? null;
}

function isMaximized(w) {
    try {
        if (typeof w.is_maximized === 'function') return w.is_maximized();
        return w.get_maximized() !== 0;
    } catch (_e) { return false; }
}

class Bridge {
    Ping() { return 'ok'; }

    ListWindows() {
        const out = allWindows().map(w => {
            const r = w.get_frame_rect();
            const ws = w.get_workspace();
            return {
                id: String(w.get_id()),
                title: w.get_title() ?? '',
                wm_class: w.get_wm_class() ?? '',
                app_id: w.get_gtk_application_id() ?? w.get_sandboxed_app_id?.() ?? '',
                pid: w.get_pid(),
                x: r.x, y: r.y, width: r.width, height: r.height,
                workspace: w.is_on_all_workspaces() ? -1 : (ws ? ws.index() : 0),
                maximized: isMaximized(w),
            };
        });
        return JSON.stringify(out);
    }

    Close(id) {
        const w = findWindow(id);
        if (!w) return false;
        w.delete(global.get_current_time());   // polite close request, like the X button
        return true;
    }

    Place(id, x, y, width, height, workspace, maximized) {
        const w = findWindow(id);
        if (!w) return false;
        const step = (name, fn) => {
            try { fn(); } catch (e) { console.error(`workspace-bridge: ${name} failed: ${e}`); }
        };
        step('unmaximize', () => { if (isMaximized(w)) w.unmaximize(); });
        step('workspace', () => {
            const wm = global.workspace_manager;
            const cur = w.get_workspace()?.index();
            if (workspace >= 0 && workspace !== cur && workspace < wm.get_n_workspaces()) {
                const target = wm.get_workspace_by_index(workspace);
                if (typeof w.change_workspace === 'function') w.change_workspace(target);
                else w.change_workspace_index(workspace, false);
            }
        });
        step('geometry', () => {
            if (maximized) {
                try { w.maximize(); } catch (_e) { w.maximize(Meta.MaximizeFlags.BOTH); }
            } else if (width > 0 && height > 0) {
                w.move_resize_frame(true, x, y, width, height);
            }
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
        if (this._owner) Gio.bus_unown_name(this._owner);
        this._owner = null;
        this._dbus?.unexport();
        this._dbus = null;
    }
}
