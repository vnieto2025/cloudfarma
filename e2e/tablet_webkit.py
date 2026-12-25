"""El recorrido completo de la tablet en WebKit, el motor de Safari en iPad (F4-01 tarea 6.4): las mismas 12 pruebas, sin impresión
silenciosa (el comprobante sale por QR o enlace) y con la revisión de axe."""
import os
import runpy
from pathlib import Path

os.environ["E2E_MOTOR"] = "webkit"
runpy.run_path(str(Path(__file__).resolve().parent / "tablet_completo.py"), run_name="__main__")
