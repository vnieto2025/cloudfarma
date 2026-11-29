from Utils.tools import now, nuevo_id
from sqlalchemy import text, DateTime, ForeignKey, Uuid
from sqlalchemy.orm import mapped_column


class Constructor:
    """ Constructor por diccionario que usa Querys.insert_data: model(data) """

    def __init__(self, data: dict):
        columns = self.__table__.columns.keys()
        for key, value in data.items():
            if key in columns:
                setattr(self, key, value)


class Registro(Constructor):
    """ Identificador UUID v7 generado por la aplicación (sin DEFAULT en la base) y fecha de creación (F1-01 §1) """

    id = mapped_column(Uuid, primary_key=True, default=nuevo_id)
    creado_en = mapped_column(DateTime(timezone=True), default=now, server_default=text("now()"), nullable=False)


class DeEmpresa(Registro):
    """ Tabla de negocio de una empresa: lleva empresa_id y política RLS (RG-16) """

    empresa_id = mapped_column(Uuid, ForeignKey("empresa.id"), nullable=False)


class SinCreado(Constructor):
    """ Tablas del esquema que no llevan creado_en (caja, rol): solo el identificador y la empresa """

    id = mapped_column(Uuid, primary_key=True, default=nuevo_id)
    empresa_id = mapped_column(Uuid, ForeignKey("empresa.id"), nullable=False)
