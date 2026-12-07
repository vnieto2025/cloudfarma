// Datos del cliente que exige cada documento de venta (F2-01 §5.2). Copia de backend/Utils/clientes.py: la caja marca en rojo
// lo que falta antes de cobrar y el servidor lo vuelve a revisar al finalizar.
export const TIPOS_DOCUMENTO = [
  ['CC', 'Cédula de ciudadanía'], ['CE', 'Cédula de extranjería'], ['NIT', 'NIT'], ['TI', 'Tarjeta de identidad'], ['PA', 'Pasaporte'],
  ['PEP', 'Permiso especial de permanencia'], ['PPT', 'Permiso por protección temporal'], ['NIE', 'NIT de otro país'],
]

export const NOMBRES_CAMPO = {
  cliente: 'datos del cliente', tipo_persona: 'tipo de persona', tipo_documento: 'tipo de documento', documento: 'número de documento',
  dv: 'dígito de verificación', nombre: 'nombre o razón social', correo: 'correo', direccion: 'dirección', municipio: 'municipio',
  responsabilidad_fiscal: 'responsabilidad fiscal',
}

export function faltantes(cliente, tipoDocumentoVenta) {
  if (tipoDocumentoVenta !== 'factura' || !cliente) return []
  const campos = ['tipo_persona', 'tipo_documento', 'documento', 'nombre', 'correo', 'direccion', 'municipio', 'responsabilidad_fiscal']
  if (cliente.tipo_documento === 'NIT') campos.splice(3, 0, 'dv')
  return campos.filter((c) => cliente[c] == null || cliente[c] === '')
}

// Dígito de verificación del NIT (módulo 11 de la DIAN), igual que backend/Utils/nit.py
const PESOS = [3, 7, 13, 17, 19, 23, 29, 37, 41, 43, 47, 53, 59, 67, 71]
export function digitoVerificacion(nit) {
  const digitos = String(nit || '').replace(/\D/g, '')
  if (!digitos) return null
  const suma = [...digitos].reverse().reduce((s, d, i) => s + Number(d) * PESOS[i], 0)
  const residuo = suma % 11
  return residuo < 2 ? residuo : 11 - residuo
}

export function documentoVisible(c) {
  if (!c) return ''
  return `${c.tipo_documento} ${c.documento}${c.dv != null && c.tipo_documento === 'NIT' ? `-${c.dv}` : ''}`
}
