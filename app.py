"""Create the Dash application and the frame shared by every page."""

import argparse
import dash
from flask import session
from flask_wtf.csrf import generate_csrf
from waitress import create_server as create_listener, serve

from auth.login import create_server
from auth.security import MAX_REQUEST
from dash import Dash, dcc, html

from callbacks.balance import register_callbacks as register_balance_callbacks
from callbacks.demand import register_callbacks as register_demand_callbacks
from callbacks.economics import register_callbacks as register_economic_callbacks
from callbacks.navigation import register_callbacks
from callbacks.optimisation import register_callbacks as register_optimisation_callbacks
from callbacks.scenarios import register_callbacks as register_scenario_callbacks
from callbacks.sensitivity import register_callbacks as register_sensitivity_callbacks
from callbacks.solar import register_callbacks as register_solar_callbacks
from config import APP_NAME, HOST, PORT
from ui import guide, icon, sidebar


class SolarDash(Dash):
    def interpolate_index(self, **kwargs):
        # Per-response tokens, never placed in the shared Dash layout.
        kwargs["metas"] += (
            f'<meta name="csrf-token" content="{generate_csrf()}">'
            f'<meta name="page-id" content="{session["page_id"]}">'
            '<script src="/auth-static/session.js"></script>'
        )
        return super().interpolate_index(**kwargs)


server = create_server(lambda: {p["path"] for p in dash.page_registry.values()})
app = SolarDash(__name__, server=server, use_pages=True, title=APP_NAME, update_title=None)

# Dash replaces the contents of page_container when the URL changes.
app.layout = html.Div([
    dcc.Location(id="url", refresh=False),
    # Interval inputs survive Dash page changes in this tab only.
    dcc.Store(id="balance-demand"),
    dcc.Store(id="balance-pv"),
    dcc.Store(id="balance-battery"),
    dcc.Store(id="active-tariff"),
    dcc.Store(id="active-costs"),
    html.A("Skip to content", href="#content", className="skip"),
    sidebar(),
    html.Button(id="dismiss", title="Dismiss navigation", tabIndex=-1),
    html.Div([
        html.Header([
            html.Button(icon("menu"), id="menu", title="Open navigation",
                        **{"aria-controls": "sidebar", "aria-expanded": "false"}),
            icon("layers"), html.Span("Workspace", className="crumb"),
            icon("chevron"), html.Strong(id="current-page"),
            html.Button([icon("book"), "Platform guide"], id="open-guide"),
        ]),
        html.Main([
            dash.page_container,
            # Dash Pages swaps the heading. Keep uploads and Plotly components
            # mounted as siblings so returning never reloads a file or provider.
            *[p["input_panel"] for p in dash.page_registry.values() if "input_panel" in p],
        ], id="content", tabIndex=-1),
    ], className="workspace"),
    guide(),
], id="shell")
register_callbacks(app)
register_demand_callbacks(app)
register_solar_callbacks(app)
register_balance_callbacks(app)
register_economic_callbacks(app)
register_sensitivity_callbacks(app)
register_optimisation_callbacks(app)
register_scenario_callbacks(app)


def start(private=False, *, open_browser=False):
    if private:
        from scripts.tailnet import private_host
        server.config["PRIVATE_HOST"] = private_host()
    options = dict(host=HOST, port=PORT, threads=4, max_request_body_size=MAX_REQUEST,
                   clear_untrusted_proxy_headers=True, expose_tracebacks=False)
    if not open_browser:
        return serve(server, **options)
    import webbrowser
    listener = create_listener(server, **options)
    try:
        url = f"http://{HOST}:{PORT}/"
        print(f"Open {url} on this computer. Keep this window open. Press Ctrl+C to stop.",
              flush=True)
        try:
            webbrowser.open(url)
        except (OSError, webbrowser.Error):
            print("Please open the address above in your browser.")
        listener.run()
    finally:
        listener.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--tailscale", action="store_true", help="Accept this Mac's private HTTPS hostname too")
    start(parser.parse_args().tailscale)
