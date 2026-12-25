// Store large snapshots locally. Keep summaries separate so listing projects
// never loads a year of private intervals into memory for every saved system.
(function () {
    function openLibrary() {
        return new Promise((resolve, reject) => {
            const request = indexedDB.open("solarlab-projects", 1);
            request.onupgradeneeded = () => {
                request.result.createObjectStore("index", {keyPath: "name"});
                request.result.createObjectStore("projects");
            };
            request.onsuccess = () => resolve(request.result);
            request.onerror = () => reject(request.error);
        });
    }

    function transact(db, action, record, name) {
        return new Promise((resolve, reject) => {
            const write = action === "save" || action === "delete";
            const tx = db.transaction(["index", "projects"], write ? "readwrite" : "readonly");
            const index = tx.objectStore("index"), projects = tx.objectStore("projects");
            let project;
            if (action === "save") {
                index.add(record.summary);
                projects.add(record.payload, record.summary.name);
            } else if (action === "delete") {
                index.delete(name);
                projects.delete(name);
            } else if (action === "load" || action === "export") {
                project = projects.get(name);
            }
            const list = index.getAll();
            tx.oncomplete = () => resolve({list: list.result, payload: project?.result});
            tx.onabort = () => reject(tx.error);
        });
    }

    async function library(record, load, download, remove, path, selected) {
        const dash = window.dash_clientside, skip = dash.no_update;
        const trigger = dash.callback_context.triggered_id;
        const empty = [skip, skip, skip, skip, skip, skip];
        const action = {"library-save-data": "save", "library-load": "load",
            "library-export": "export", "library-delete": "delete"}[trigger] || "list";
        if (action === "list" && path !== "/saved-scenarios") return empty;
        const error = text => [skip, skip, skip, text, null, skip];
        if (action === "save" && record?.error) return error(record.error);
        if (action !== "list" && action !== "save" && !selected) return error("Select a scenario first.");
        let db;
        try {
            db = await openLibrary();
            const {list, payload} = await transact(db, action, record, selected);
            if (action === "save") selected = record.summary.name;
            if (!list.some(row => row.name === selected)) selected = list[0]?.name || null;
            const options = list.map(row => ({label: row.name, value: row.name}));
            let status = "", backup = skip, restore = null;
            if (action === "save") status = "Saved " + selected + " in this browser.";
            if (action === "delete") status = "Scenario deleted from this browser.";
            if (action === "load" || action === "export") {
                if (!payload) return error("Scenario unavailable. Reopen the library.");
                if (action === "load") restore = {payload, token: Date.now()};
                else backup = {content: payload, filename: "solarlab-scenario.json", type: "application/json"};
            }
            return [list, options, selected, status, restore, backup];
        } catch (err) {
            if (err?.name === "ConstraintError") return error("Name already saved. Choose another name.");
            return error("Cannot access local storage. Check browser permissions and available space.");
        } finally {
            db?.close();
        }
    }

    window.dash_clientside = window.dash_clientside || {};
    window.dash_clientside.solarlab = {library};
})();
