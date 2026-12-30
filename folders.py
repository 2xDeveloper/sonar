"""Where Sonar keeps its files. data/ and reports/ stay on this computer and out of git."""
import pathlib

HERE = pathlib.Path(__file__).parent
DATA, REPORTS, UI = HERE / "data", HERE / "reports", HERE / "ui"
