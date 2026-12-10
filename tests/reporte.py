"""Genera un reporte HTML local con enlaces a la evidencia de Selenium."""

from html import escape


def fila(escenario):
    estado = "Falló" if escenario["detalle"] else "Aprobado"
    clase = "fallo" if escenario["detalle"] else "exito"
    enlaces = " · ".join(
        f'<a href="{escape(url)}">Captura {indice}</a>'
        for indice, url in enumerate(escenario["capturas"], start=1)
    ) or "Captura no disponible"
    detalle = escenario["detalle"]
    error = f"<details><summary>Ver error</summary><pre>{escape(detalle)}</pre></details>" if detalle else ""
    return f"""
      <tr>
        <th scope="row">{escape(escenario['caso'])}</th>
        <td>{escape(escenario['tipo'])}</td>
        <td>{escape(escenario['nombre'])}{error}</td>
        <td class="{clase}">{estado}</td>
        <td>{escenario['duracion']:.2f} s</td>
        <td>{enlaces}</td>
      </tr>"""


def escribir_reporte(salida, fecha, navegador, escenarios):
    archivo = salida / "reporte.html"
    total = len(escenarios)
    fallos = sum(bool(escenario["detalle"]) for escenario in escenarios)
    capturas = sum(len(escenario["capturas"]) for escenario in escenarios)
    filas = "".join(fila(escenario) for escenario in escenarios)
    archivo.write_text(f"""<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Resultados Selenium · BiblioGest</title>
<style>
  * {{ box-sizing: border-box }}
  body {{ margin: 0; padding: 2rem clamp(1rem, 4vw, 3rem); background: #f3f6fb;
      color: #17263c; font: 16px/1.55 system-ui, sans-serif }}
  main {{ max-width: 1120px; margin: auto }}
  h1 {{ margin: 0; font-size: clamp(1.65rem, 4vw, 2.4rem) }}
  .resumen {{ display: flex; flex-wrap: wrap; gap: .7rem; padding: 0; list-style: none }}
  .resumen li {{ background: white; border: 1px solid #c5d4e7; border-radius: .5rem;
      padding: .6rem 1rem }}
  .panel {{ overflow: auto; background: white; border: 1px solid #c5d4e7; border-radius: .55rem }}
  table {{ width: 100%; min-width: 700px; border-collapse: collapse; text-align: left }}
  th, td {{ padding: .75rem; border-bottom: 1px solid #d7e0ed; vertical-align: top }}
  thead {{ background: #e9eff8 }}
  tr:last-child > * {{ border-bottom: 0 }}
  .exito {{ color: #1c5339; font-weight: 650 }}
  .fallo {{ color: #9e2428; font-weight: 650 }}
  a {{ color: #174da5 }}
  pre {{ max-width: 32rem; white-space: pre-wrap; overflow-wrap: anywhere }}
</style>
</head>
<body>
<main>
  <h1>Resultados de Selenium</h1>
  <p>BiblioGest · Release 1.0 · {escape(fecha.strftime('%Y-%m-%d %H:%M:%S %z'))} · {escape(navegador)}</p>
  <ul class="resumen" aria-label="Resumen de la ejecución">
    <li><strong>{total}</strong> escenarios</li>
    <li class="exito"><strong>{total - fallos}</strong> aprobados</li>
    <li class="fallo"><strong>{fallos}</strong> fallidos</li>
    <li><strong>{capturas}</strong> capturas</li>
  </ul>
  <div class="panel" role="region" aria-label="Detalle por escenario" tabindex="0">
    <table>
      <thead><tr><th scope="col">Caso</th><th scope="col">Tipo</th><th scope="col">Verificación</th>
        <th scope="col">Resultado</th><th scope="col">Duración</th><th scope="col">Evidencia</th></tr></thead>
      <tbody>{filas}
      </tbody>
    </table>
  </div>
</main>
</body>
</html>
""", encoding="utf-8")
    return archivo
