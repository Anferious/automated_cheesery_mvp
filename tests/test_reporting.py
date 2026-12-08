from cheesery.application.reporting import export_excel, export_word
from cheesery.application.simulation import SimulationService
from cheesery.domain.recipes import clone_recipe


def test_reports_are_created(tmp_path):
    simulation = SimulationService("Гауда", clone_recipe("Гауда (Gouda)"))
    simulation.start()
    simulation.tick(0.1)
    xlsx = tmp_path / "report.xlsx"
    docx = tmp_path / "report.docx"
    export_excel(xlsx, simulation)
    export_word(docx, simulation)
    assert xlsx.exists() and xlsx.stat().st_size > 0
    assert docx.exists() and docx.stat().st_size > 0
