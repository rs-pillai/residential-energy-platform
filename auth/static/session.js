// This script runs before Dash. Never forward the CSRF token to another origin.
(() => {
    const token = document.querySelector('meta[name="csrf-token"]').content;
    const original = window.fetch.bind(window);
    let locked = false;
    function lock() {
        if (locked) return;
        locked = true;
        document.documentElement.style.visibility = "hidden";
        location.replace("/login?next=" + encodeURIComponent(location.pathname));
    }
    window.fetch = async (resource, init = {}) => {
        const url = new URL(resource.url || resource, location.href);
        if (url.origin !== location.origin) return original(resource, init);
        const method = (init.method || resource.method || "GET").toUpperCase();
        if (!["GET", "HEAD", "OPTIONS"].includes(method)) {
            const headers = new Headers(init.headers || resource.headers);
            headers.set("X-CSRFToken", token);
            init = {...init, headers, redirect: "error"};
        }
        const response = await original(resource, init);
        if ([401, 403].includes(response.status)) {
            lock();
            throw new Error("Session unavailable");
        }
        return response;
    };

    let activity = false;
    for (const event of ["pointerdown", "keydown", "wheel", "touchmove"]) {
        window.addEventListener(event, () => {activity = true;}, {passive:true});
    }
    async function check() {
        try {
            const result = await fetch(activity ? "/auth/activity" : "/auth/session",
                {method:activity ? "POST" : "GET", cache:"no-store"});
            activity = false;
            if (!result.ok) return lock();
            const user = await result.json();
            if (user.page !== document.querySelector('meta[name="page-id"]').content) return lock();
            const label = document.getElementById("account-name");
            if (label) label.textContent = user.name;
            document.documentElement.style.visibility = "";
        } catch { lock(); }
    }
    window.addEventListener("pageshow", check);
    window.addEventListener("pagehide", () => document.documentElement.style.visibility = "hidden");
    document.addEventListener("visibilitychange", () => {
        if (document.hidden) document.documentElement.style.visibility = "hidden";
        else check();
    });
    setInterval(() => {if (!document.hidden) check();}, 20000);
    document.addEventListener("click", event => {
        if (!event.target.closest("#sign-out")) return;
        const form = document.createElement("form");
        form.method = "post";
        form.action = "/logout";
        const field = document.createElement("input");
        Object.assign(field, {type:"hidden", name:"csrf_token", value:token});
        form.append(field);
        document.body.append(form);
        form.submit();
    });
    // React mounts the sidebar asynchronously.
    const observer = new MutationObserver(() => {
        if (document.getElementById("account-name")) {
            observer.disconnect();
            check();
        }
    });
    observer.observe(document.documentElement, {childList:true, subtree:true});
})();
