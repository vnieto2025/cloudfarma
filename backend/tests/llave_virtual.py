""" Autenticador WebAuthn por software: hace lo que haría Windows Hello o una llave USB, para probar sin navegador """
import hashlib
import json
import os
import struct
import cbor2
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from webauthn.helpers import bytes_to_base64url as b64


class LlaveVirtual:
    def __init__(self, origen=None, sitio="localhost", verifica=True):
        self.origen = origen or os.getenv("PUBLIC_URL", "http://localhost:5174").rstrip("/")
        self.sitio = sitio
        self.verifica = verifica
        self.privada = ec.generate_private_key(ec.SECP256R1())
        self.id = os.urandom(32)
        self.contador = 0

    def _datos(self, adjunto=b""):
        banderas = 0x01 | (0x04 if self.verifica else 0) | (0x40 if adjunto else 0)
        return hashlib.sha256(self.sitio.encode()).digest() + bytes([banderas]) + struct.pack(">I", self.contador) + adjunto

    def _cliente(self, tipo, desafio):
        return json.dumps({"type": tipo, "challenge": desafio, "origin": self.origen, "crossOrigin": False}).encode()

    def registrar(self, opciones):
        n = self.privada.public_key().public_numbers()
        cose = cbor2.dumps({1: 2, 3: -7, -1: 1, -2: n.x.to_bytes(32, "big"), -3: n.y.to_bytes(32, "big")})
        datos = self._datos(bytes(16) + struct.pack(">H", len(self.id)) + self.id + cose)
        return {"id": b64(self.id), "rawId": b64(self.id), "type": "public-key", "response": {
            "clientDataJSON": b64(self._cliente("webauthn.create", opciones["challenge"])),
            "attestationObject": b64(cbor2.dumps({"fmt": "none", "attStmt": {}, "authData": datos}))}}

    def firmar(self, opciones):
        self.contador += 1
        datos, cliente = self._datos(), self._cliente("webauthn.get", opciones["challenge"])
        firma = self.privada.sign(datos + hashlib.sha256(cliente).digest(), ec.ECDSA(hashes.SHA256()))
        return {"id": b64(self.id), "rawId": b64(self.id), "type": "public-key", "response": {
            "clientDataJSON": b64(cliente), "authenticatorData": b64(datos), "signature": b64(firma)}}
