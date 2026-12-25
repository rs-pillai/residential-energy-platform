from ui import ANALYSIS, register_page

register_page(
    __name__,
    name="Sensitivity Analysis",
    path="/sensitivity-analysis",
    order=8,
    group=ANALYSIS,
    symbol="sliders",
    summary="Explore parameter effects",
    scope=[
        ("Parameters", "Select assumptions and specify tested ranges in their original units."),
        ("Comparison", "Hold other assumptions at their baseline values."),
        ("Response", "Compare changes in selected energy and economic metrics."),
    ],
)
