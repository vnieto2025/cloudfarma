"""
Trabajos en segundo plano de las importaciones (F1-03 §8: "valida todo el archivo en segundo plano"; "con progreso visible").

La petición responde de una vez (202) y un hilo hace el trabajo con su propia sesión de base de datos, dentro de la
empresa de quien lo pidió (RLS). El avance y la respuesta final quedan en la fila de `importacion`; la interfaz los
consulta con /importacion/estado.
"""
import json
import threading
import traceback
from sqlalchemy import text
from Config.db import SessionLocal
from Utils.contexto import fijar_empresa
from Utils.tools import CustomException


def guardar_estado(ctx: dict, importacion_id, **campos):
    db = SessionLocal()
    try:
        fijar_empresa(db, ctx["empresa_id"], ctx.get("usuario_id"))
        sets = ", ".join(f"{k} = :{k}" if k != "resultado" else "resultado = CAST(:resultado AS jsonb)" for k in campos)
        valores = {k: (json.dumps(v, default=str) if k == "resultado" and v is not None else v) for k, v in campos.items()}
        db.execute(text(f"UPDATE importacion SET {sets} WHERE id = :id"), {**valores, "id": importacion_id})
        db.commit()
    finally:
        db.close()


def lanzar(clase, ctx: dict, metodo: str, data: dict, importacion_id):
    """ Ejecuta clase(db, ctx).metodo(data) en un hilo y guarda su respuesta en la importación """
    contexto = dict(ctx)

    def correr():
        db = SessionLocal()
        try:
            respuesta = getattr(clase(db, contexto), metodo)(data)
            cuerpo = json.loads(respuesta.body)
            resultado = {"code": cuerpo["code"], "message": cuerpo["message"], "data": cuerpo["data"]}
        except CustomException as error:
            db.rollback()
            resultado = {"code": error.codigo, "message": error.message, "data": error.data}
        except Exception:
            db.rollback()
            traceback.print_exc()
            resultado = {"code": 500, "message": "Hubo un problema procesando el archivo. Inténtalo de nuevo.", "data": {}}
        finally:
            db.close()
        guardar_estado(contexto, importacion_id, trabajo=None, progreso=100, resultado=resultado)

    hilo = threading.Thread(target=correr, name=f"importacion-{importacion_id}", daemon=True)
    hilo.start()
    return hilo
