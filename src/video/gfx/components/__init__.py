"""Registry of the animated graphics. To add a component: create its file, import it here,
and add it to the tuple below. The scene's 'visual_type' picks the component."""
from src.video.gfx.components.base import Component
from src.video.gfx.components.checklist import Checklist
from src.video.gfx.components.comparison import Comparison
from src.video.gfx.components.gauge import Gauge
from src.video.gfx.components.information_card import InformationCard
from src.video.gfx.components.progress_bar import ProgressBars
from src.video.gfx.components.statistic import Statistic
from src.video.gfx.components.title_reveal import TitleReveal
from src.video.gfx.components.warning import WarningCard
from src.video.gfx.components.flow_diagram import FlowDiagram
from src.video.gfx.components.process_diagram import ProcessDiagram
from src.video.gfx.components.timeline import Timeline
from src.video.gfx.components.phone_mockup import PhoneMockup

COMPONENTS = {
    component.visual_type: component
    for component in (TitleReveal, InformationCard, Statistic, ProgressBars, Gauge, Comparison, WarningCard,
                      Checklist, FlowDiagram, ProcessDiagram, Timeline, PhoneMockup)}


def get_component(visual_type: str) -> type[Component]:
    if visual_type not in COMPONENTS:
        raise ValueError(f"Unknown visual_type '{visual_type}'. Available: {', '.join(COMPONENTS)}")
    return COMPONENTS[visual_type]