const btnGil = document.getElementById("btn-gil");
const btnParalelo = document.getElementById("btn-paralelo");
const panelProgreso = document.getElementById("panel-progreso");
const tituloProgreso = document.getElementById("titulo-progreso");
const barrasContenedor = document.getElementById("barras");
const panelResultado = document.getElementById("panel-resultado");
const resultadoContenido = document.getElementById("resultado-contenido");
const inputImagenes = document.getElementById("input-imagenes");
const btnDiagnosticar = document.getElementById("btn-diagnosticar");
const tarjetasContenedor = document.getElementById("tarjetas-diagnostico");

let barras = {};
let modoActual = null; // "gil" | "paralelo" | "diagnostico"

function claveGrupo(data) {
  return data.modo ? data.modo : `procesos-${data.procesos}`;
}

function reiniciarPanel(titulo) {
  panelProgreso.style.display = "block";
  panelResultado.style.display = "none";
  tituloProgreso.textContent = titulo;
  barrasContenedor.innerHTML = "";
  barras = {};
}

function crearBarra(id, etiqueta, total) {
  const contenedor = document.createElement("div");
  contenedor.className = "barra-proceso";
  contenedor.innerHTML = `
    <div class="etiqueta"><span>${etiqueta}</span><span class="conteo">0 / ${total}</span></div>
    <div class="barra-fondo"><div class="barra-relleno"></div></div>
  `;
  barrasContenedor.appendChild(contenedor);
  barras[id] = contenedor;
}

function actualizarBarra(id, done, total) {
  const contenedor = barras[id];
  if (!contenedor) return;
  const pct = total > 0 ? Math.min(100, (done / total) * 100) : 0;
  contenedor.querySelector(".barra-relleno").style.width = pct + "%";
  contenedor.querySelector(".conteo").textContent = `${done} / ${total}`;
}

function deshabilitarBotones(deshabilitado) {
  btnGil.disabled = deshabilitado;
  btnParalelo.disabled = deshabilitado;
  btnDiagnosticar.disabled = deshabilitado;
}

function renderTarjetaResultado(resultado) {
  const tarjeta = document.createElement("div");
  tarjeta.className = `tarjeta riesgo-${resultado.riesgo}`;
  const confianza =
    resultado.confianza !== null && resultado.confianza !== undefined
      ? `<div class="confianza">Confianza: ${(resultado.confianza * 100).toFixed(1)}%</div>`
      : "";
  tarjeta.innerHTML = `
    <div class="archivo">${resultado.archivo}</div>
    <span class="badge riesgo-${resultado.riesgo}">${resultado.riesgo}</span>
    <div class="clase">${resultado.nombre}</div>
    <div class="mensaje">${resultado.mensaje}</div>
    ${confianza}
  `;
  tarjetasContenedor.appendChild(tarjeta);
}

const eventos = new EventSource("/events");

eventos.onmessage = (e) => {
  const data = JSON.parse(e.data);

  if (data.tipo === "inicio") {
    const grupo = claveGrupo(data);
    const titulo = data.modo ? `Ejecutando — ${data.modo}` : `Ejecutando — ${data.procesos} proceso(s)`;
    reiniciarPanel(titulo);
    data.lotes.forEach((total, i) => {
      crearBarra(`${grupo}-${i + 1}`, `Proceso ${i + 1} (${total} imágenes)`, total);
    });
  }

  if (data.tipo === "progreso") {
    const grupo = claveGrupo(data);
    actualizarBarra(`${grupo}-${data.worker_id}`, data.done, data.total);
  }

  if (data.tipo === "resultado") {
    resultadoContenido.innerHTML += `<p>${data.modo}: <strong>${data.tiempo.toFixed(2)}s</strong></p>`;
  }

  if (data.tipo === "resultado_procesos") {
    resultadoContenido.innerHTML += `<p>${data.procesos} proceso(s): <strong>${data.tiempo.toFixed(2)}s</strong></p>`;
  }

  if (data.tipo === "speedup_final") {
    const filas = Object.keys(data.speedups)
      .map(
        (n) =>
          `<tr><td>${n}</td><td>${data.tiempos[n].toFixed(2)}s</td><td>${data.speedups[n].toFixed(2)}x</td></tr>`
      )
      .join("");
    resultadoContenido.innerHTML += `
      <table>
        <thead><tr><th>Procesos</th><th>Tiempo</th><th>Speedup</th></tr></thead>
        <tbody>${filas}</tbody>
      </table>`;
  }

  if (data.tipo === "diagnostico_final") {
    data.resultados.forEach(renderTarjetaResultado);
  }

  if (data.tipo === "fin") {
    if (modoActual !== "diagnostico") {
      panelResultado.style.display = "block";
    }
    deshabilitarBotones(false);
  }
};

async function iniciar(endpoint) {
  modoActual = endpoint.includes("gil") ? "gil" : "paralelo";
  deshabilitarBotones(true);
  resultadoContenido.innerHTML = "";
  await fetch(endpoint, { method: "POST" });
}

async function diagnosticar() {
  const archivos = inputImagenes.files;
  if (!archivos || archivos.length === 0) {
    alert("Selecciona al menos una imagen.");
    return;
  }

  modoActual = "diagnostico";
  deshabilitarBotones(true);
  tarjetasContenedor.innerHTML = "";

  const formData = new FormData();
  for (const archivo of archivos) {
    formData.append("archivos", archivo);
  }

  try {
    const respuesta = await fetch("/diagnosticar", { method: "POST", body: formData });
    const data = await respuesta.json();

    if (!respuesta.ok) {
      alert(data.detail || "No se pudo diagnosticar la imagen.");
      deshabilitarBotones(false);
      return;
    }

    if (data.status === "listo") {
      // 1 sola imagen: respuesta instantánea, sin pasar por /events.
      data.resultados.forEach(renderTarjetaResultado);
      deshabilitarBotones(false);
    }
    // Si data.status === "iniciado" (varias imágenes), el resto llega por
    // /events: "inicio" -> "progreso" -> "diagnostico_final" -> "fin".
  } catch (err) {
    alert("Error al conectar con el servidor.");
    deshabilitarBotones(false);
  }
}

btnGil.addEventListener("click", () => iniciar("/iniciar/gil"));
btnParalelo.addEventListener("click", () => iniciar("/iniciar/paralelo"));
btnDiagnosticar.addEventListener("click", diagnosticar);
