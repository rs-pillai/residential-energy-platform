"""Event handlers for the navigation drawer, guide and current page label."""

from dash import ALL, Input, Output, State, ctx, page_registry


def register_callbacks(app):
    @app.callback(
        Output("shell", "className"),
        Output("menu", "aria-expanded"),
        Input("menu", "n_clicks"),
        Input("dismiss", "n_clicks"),
        Input("close-menu", "n_clicks"),
        Input({"type": "navigation", "page": ALL}, "n_clicks"),
        Input("url", "pathname"),
        State("menu", "aria-expanded"),
        prevent_initial_call=True,
    )
    def toggle_menu(_menu, _dismiss, _close, _links, _path, expanded):
        if ctx.triggered_id == "menu" and expanded == "false":
            return "menu-open", "true"
        return "", "false"

    # A native dialog handles focus, keyboard navigation and Escape in the browser.
    app.clientside_callback(
        """function (clicks, path) {
            const guide = document.getElementById("guide");
            const topics = guide.querySelector(".guide-topics");
            let active;
            for (const entry of topics.querySelectorAll("details")) {
                entry.open = entry.dataset.page === path;
                if (entry.open) active = entry;
            }
            guide.showModal();
            topics.scrollTop = active ? active.offsetTop - topics.offsetTop : 0;
            return window.dash_clientside.no_update;
        }""",
        Output("guide", "open"),
        Input("open-guide", "n_clicks"), State("url", "pathname"),
        prevent_initial_call=True,
    )

    @app.callback(Output("current-page", "children"), Input("url", "pathname"))
    def page_name(pathname):
        for page in page_registry.values():
            if page["relative_path"] == pathname:
                return page["name"]
        return "Page not found"
