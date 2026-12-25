"""An empty grid shows the proposed scenario index without inventing records."""

import dash
import dash_ag_grid as dag

from config import APP_NAME
from ui import WORKSPACE, module_layout

NAME = "Saved Scenarios"
dash.register_page(__name__, path="/saved-scenarios", name=NAME,
                   title=f"{NAME} · {APP_NAME}", order=1, group=WORKSPACE, icon="folder")

layout = module_layout(
    NAME, "folder", "Scenario storage and retrieval are planned for a later phase.",
    dag.AgGrid(
        columnDefs=[{"field": field} for field in ("scenario", "description", "updated")],
        defaultColDef={"flex": 1, "minWidth": 125},
        rowData=[],
        dashGridOptions={"localeText": {"noRowsToShow": "No saved scenarios"}},
        style={"height": 250},
    ),
)
