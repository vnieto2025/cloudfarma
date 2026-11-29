""" Ejecuta a mano el proceso nocturno del inventario (el servidor lo hace solo a las 00:05) """
from Utils.nocturno import ejecutar

if __name__ == "__main__":
    for empresa, resultado in ejecutar().items():
        print(empresa, resultado)
