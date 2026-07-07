// ============================================================
// DiagnoSkin frontend — SPA con navegación por hash
// Sin dependencias más allá de Tailwind CDN, Lucide y jsPDF (via CDN).
// No modifica el backend: consume los mismos endpoints ya existentes.
// ============================================================

// ---------- Estado y almacenamiento ----------
const STORAGE_KEY = 'diagnoskin_historial_v1';
const CONFIG_KEY  = 'diagnoskin_config_v1';

const ZONAS = [
  'No especificado', 'Cabeza / cara', 'Cuello', 'Tórax anterior', 'Espalda',
  'Abdomen', 'Brazo derecho', 'Brazo izquierdo', 'Mano derecha', 'Mano izquierda',
  'Muslo derecho', 'Muslo izquierdo', 'Pierna derecha', 'Pierna izquierda',
  'Pie derecho', 'Pie izquierdo', 'Genital / perineal'
];

const CLASES_INFO = {
  nv:    { nombre: 'Nevus melanocítico',   riesgo: 'benigno',    desc: 'Lunar común. Es la lesión pigmentada más frecuente y en la mayoría de casos es completamente benigno.' },
  mel:   { nombre: 'Melanoma',              riesgo: 'maligno',    desc: 'Tumor maligno de melanocitos. Requiere evaluación dermatológica urgente. La detección temprana es crítica.' },
  bkl:   { nombre: 'Queratosis benigna',   riesgo: 'benigno',    desc: 'Grupo de lesiones benignas: queratosis seborreicas, léntigos solares y lesiones tipo liquen plano.' },
  bcc:   { nombre: 'Carcinoma basocelular',riesgo: 'maligno',    desc: 'Cáncer de piel más común. De crecimiento lento y baja tendencia a metástasis, pero requiere tratamiento.' },
  akiec: { nombre: 'Queratosis actínica',  riesgo: 'premaligno', desc: 'Lesión premaligna causada por daño solar. Puede evolucionar a carcinoma escamoso si no se trata.' },
  vasc:  { nombre: 'Lesión vascular',       riesgo: 'benigno',    desc: 'Incluye angiomas, hemangiomas y otras lesiones vasculares. Generalmente benignas.' },
  df:    { nombre: 'Dermatofibroma',        riesgo: 'benigno',    desc: 'Nódulo firme benigno, habitualmente en piernas. No requiere tratamiento salvo por motivos estéticos.' },
};

const FAQ = [
  { q: '¿Puedo confiar en el resultado del modelo?',
    a: 'No como diagnóstico definitivo. Es una herramienta académica de apoyo al tamizaje. El resultado debe validarse siempre con un dermatólogo, especialmente ante lesiones premalignas o malignas.' },
  { q: '¿Por qué la confianza es baja a veces?',
    a: 'El modelo fue entrenado con imágenes dermatoscópicas (tomadas con un dermatoscopio en condiciones controladas). Fotos de cámara común están fuera de esa distribución, así que la confianza baja. Aun así, la clase predicha puede orientar.' },
  { q: '¿Se guardan mis fotos en algún servidor?',
    a: 'El diagnóstico se procesa en el servidor local para clasificar la imagen, pero el historial que ves en esta app se guarda únicamente en el navegador (localStorage). Nada se envía a la nube.' },
  { q: '¿Cuándo debo consultar de urgencia?',
    a: 'Ante cualquier resultado "maligno" o "premaligno", ante lesiones que cambian rápido, sangran, pican persistentemente, o cumplen varios criterios ABCDE. No esperes: pide cita con dermatología.' },
  { q: '¿Qué es la regla ABCDE?',
    a: 'Un método rápido para identificar posibles melanomas: Asimetría, Bordes irregulares, Color desigual, Diámetro mayor a 6 mm y Evolución (cambios recientes). Si dos o más aplican, consulta.' },
];

const RIESGO_PASO = {
  benigno:    { titulo: 'Seguimiento habitual',      icon: 'check-circle-2', texto: 'Lesión de aspecto benigno. Se recomienda control dermatológico anual o si notas cambios (usa la sección Comparar).' },
  premaligno: { titulo: 'Consulta recomendada',      icon: 'alert-circle',   texto: 'Se sugiere valoración dermatológica en las próximas 4–6 semanas. Evita exposición solar sin protección y no manipules la lesión.' },
  maligno:    { titulo: 'Derivación prioritaria',    icon: 'alert-octagon',  texto: 'Se recomienda consulta dermatológica prioritaria. Lleva el historial exportado a la cita para facilitar la evaluación.' },
};

let config = cargarConfig();
let resultadoActual = null;  // último diagnóstico mostrado (para "guardar")
let filesActuales = [];      // archivos seleccionados para diagnosticar
let modoActual = null;       // 'gil' | 'paralelo' | 'diagnostico'
let streamCamara = null;
let barras = {};

// ---------- Utilidades ----------
function $(id) { return document.getElementById(id); }
function $$(sel) { return document.querySelectorAll(sel); }

function cargarConfig() {
  try {
    return JSON.parse(localStorage.getItem(CONFIG_KEY)) || { tema: 'claro', recorte: true, autoguardar: false };
  } catch { return { tema: 'claro', recorte: true, autoguardar: false }; }
}
function guardarConfig() { localStorage.setItem(CONFIG_KEY, JSON.stringify(config)); }

function cargarHistorial() {
  try { return JSON.parse(localStorage.getItem(STORAGE_KEY)) || []; }
  catch { return []; }
}
function guardarHistorial(lista) { localStorage.setItem(STORAGE_KEY, JSON.stringify(lista)); }

function uuid() { return 'id-' + Math.random().toString(36).slice(2, 10) + Date.now().toString(36); }

function fmtFecha(iso) {
  const d = new Date(iso);
  return d.toLocaleString('es-PE', { day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' });
}

function toast(msg, ms = 2500) {
  const t = $('toast');
  t.textContent = msg;
  t.classList.remove('hidden');
  clearTimeout(toast._t);
  toast._t = setTimeout(() => t.classList.add('hidden'), ms);
}

function renderIcons() {
  if (window.lucide) window.lucide.createIcons();
}

// ---------- Tema ----------
function aplicarTema() {
  document.documentElement.classList.toggle('dark', config.tema === 'oscuro');
  const cb = $('config-tema');
  if (cb) cb.checked = config.tema === 'oscuro';
}
$('btn-toggle-tema').addEventListener('click', () => {
  config.tema = config.tema === 'oscuro' ? 'claro' : 'oscuro';
  guardarConfig();
  aplicarTema();
});

// ---------- Navegación SPA ----------
function navegar(vista) {
  $$('[data-vista-content]').forEach(el => el.classList.add('hidden'));
  const target = $(`vista-${vista}`);
  if (target) target.classList.remove('hidden');
  $$('[data-nav]').forEach(a => {
    a.classList.toggle('activo', a.dataset.vista === vista);
  });
  // Cerrar sidebar en móvil al navegar
  if (window.innerWidth < 1024) $('sidebar').classList.add('-translate-x-full');
  // Cargas por vista
  if (vista === 'historial') renderHistorial();
  if (vista === 'guia') renderGuia();
  renderIcons();
}
window.addEventListener('hashchange', () => {
  const vista = (location.hash || '#diagnostico').slice(1);
  navegar(vista);
});
$$('[data-nav]').forEach(a => {
  a.addEventListener('click', (e) => {
    // El hash cambia y se dispara hashchange; no necesitamos preventDefault.
  });
});

// Toggle sidebar (móvil)
$('btn-toggle-sidebar').addEventListener('click', () => {
  $('sidebar').classList.toggle('-translate-x-full');
});

// ---------- Estado del servidor (SSE + ping simple) ----------
function marcarServidor(ok, txt) {
  $('estado-servidor-dot').classList.toggle('ok', !!ok);
  $('estado-servidor-dot').classList.toggle('err', !ok);
  $('estado-servidor-txt').textContent = txt;
}

// ---------- SSE ----------
const eventos = new EventSource('/events');
eventos.onopen = () => marcarServidor(true, 'Conectado');
eventos.onerror = () => marcarServidor(false, 'Desconectado');

eventos.onmessage = (e) => {
  const data = JSON.parse(e.data);
  const ctx = ctxProgreso();

  if (data.tipo === 'inicio') {
    const grupo = data.modo ? data.modo : `procesos-${data.procesos}`;
    const titulo = data.modo ? `Ejecutando — ${data.modo}` : `Ejecutando — ${data.procesos} proceso(s)`;
    reiniciarPanelProgreso(ctx, titulo);
    data.lotes.forEach((total, i) => {
      crearBarra(ctx, `${grupo}-${i + 1}`, `Proceso ${i + 1} · ${total} imágenes`, total);
    });
  }
  if (data.tipo === 'progreso') {
    const grupo = data.modo ? data.modo : `procesos-${data.procesos}`;
    actualizarBarra(ctx, `${grupo}-${data.worker_id}`, data.done, data.total);
  }
  if (data.tipo === 'resultado') {
    ctx.resultado.innerHTML += `<div class="text-sm py-1"><span class="text-slate-500">${data.modo}:</span> <strong>${data.tiempo.toFixed(2)}s</strong></div>`;
  }
  if (data.tipo === 'resultado_procesos') {
    ctx.resultado.innerHTML += `<div class="text-sm py-1"><span class="text-slate-500">${data.procesos} proceso(s):</span> <strong>${data.tiempo.toFixed(2)}s</strong></div>`;
  }
  if (data.tipo === 'speedup_final') {
    const filas = Object.keys(data.speedups).map(n =>
      `<tr class="border-t border-slate-100 dark:border-slate-800">
         <td class="py-1.5 px-2">${n}</td>
         <td class="py-1.5 px-2 text-right">${data.tiempos[n].toFixed(2)}s</td>
         <td class="py-1.5 px-2 text-right"><strong>${data.speedups[n].toFixed(2)}×</strong></td>
       </tr>`).join('');
    ctx.resultado.innerHTML += `
      <table class="w-full text-sm mt-3">
        <thead class="text-xs text-slate-500"><tr>
          <th class="text-left px-2 py-1">Procesos</th>
          <th class="text-right px-2 py-1">Tiempo</th>
          <th class="text-right px-2 py-1">Speedup</th>
        </tr></thead>
        <tbody>${filas}</tbody>
      </table>`;
  }
  if (data.tipo === 'diagnostico_final') {
    // Lote de varias imágenes
    mostrarResultadosDiagnostico(data.resultados);
  }
  if (data.tipo === 'fin') {
    if (ctx.panelResultado && modoActual !== 'diagnostico') ctx.panelResultado.classList.remove('hidden');
    deshabilitarBotones(false);
    modoActual = null;
  }
};

function ctxProgreso() {
  if (modoActual === 'gil') {
    return {
      panelProgreso: $('panel-progreso-gil'),
      panelResultado: $('panel-resultado-gil'),
      titulo: $('titulo-progreso-gil'),
      contenedor: $('barras-gil'),
      resultado: $('resultado-gil'),
    };
  }
  if (modoActual === 'paralelo') {
    return {
      panelProgreso: $('panel-progreso-par'),
      panelResultado: $('panel-resultado-par'),
      titulo: $('titulo-progreso-par'),
      contenedor: $('barras-par'),
      resultado: $('resultado-par'),
    };
  }
  return {
    panelProgreso: $('panel-progreso-diag'),
    panelResultado: null,
    titulo: $('titulo-progreso-diag'),
    contenedor: $('barras-diag'),
    resultado: null,
  };
}

function reiniciarPanelProgreso(ctx, titulo) {
  if (!ctx.panelProgreso) return;
  ctx.panelProgreso.classList.remove('hidden');
  if (ctx.panelResultado) ctx.panelResultado.classList.add('hidden');
  ctx.titulo.textContent = titulo;
  ctx.contenedor.innerHTML = '';
  barras = {};
}
function crearBarra(ctx, id, etiqueta, total) {
  const div = document.createElement('div');
  div.className = 'barra-proceso';
  div.innerHTML = `
    <div class="etiqueta"><span>${etiqueta}</span><span class="conteo">0 / ${total}</span></div>
    <div class="barra-fondo"><div class="barra-relleno"></div></div>`;
  ctx.contenedor.appendChild(div);
  barras[id] = div;
}
function actualizarBarra(ctx, id, done, total) {
  const div = barras[id];
  if (!div) return;
  const pct = total > 0 ? Math.min(100, (done / total) * 100) : 0;
  div.querySelector('.barra-relleno').style.width = pct + '%';
  div.querySelector('.conteo').textContent = `${done} / ${total}`;
}

function deshabilitarBotones(desh) {
  ['btn-gil', 'btn-paralelo', 'btn-diagnosticar', 'btn-abrir-camara', 'btn-capturar', 'btn-comparar']
    .forEach(id => { const b = $(id); if (b) b.disabled = desh; });
}

// ---------- Demos ----------
async function iniciarDemo(endpoint, modo) {
  modoActual = modo;
  deshabilitarBotones(true);
  const ctx = ctxProgreso();
  if (ctx.resultado) ctx.resultado.innerHTML = '';
  await fetch(endpoint, { method: 'POST' });
}
$('btn-gil').addEventListener('click', () => iniciarDemo('/iniciar/gil', 'gil'));
$('btn-paralelo').addEventListener('click', () => iniciarDemo('/iniciar/paralelo', 'paralelo'));

// ---------- Diagnóstico: subir archivos ----------
const dropzone = $('dropzone');
const inputImagenes = $('input-imagenes');

['dragenter', 'dragover'].forEach(ev =>
  dropzone.addEventListener(ev, (e) => { e.preventDefault(); dropzone.classList.add('arrastrando'); }));
['dragleave', 'drop'].forEach(ev =>
  dropzone.addEventListener(ev, (e) => { e.preventDefault(); dropzone.classList.remove('arrastrando'); }));
dropzone.addEventListener('drop', (e) => {
  filesActuales = Array.from(e.dataTransfer.files).filter(f => /image\/(jpeg|png)/.test(f.type));
  actualizarListaArchivos();
});
inputImagenes.addEventListener('change', () => {
  filesActuales = Array.from(inputImagenes.files);
  actualizarListaArchivos();
});
function actualizarListaArchivos() {
  const cont = $('lista-archivos');
  cont.innerHTML = filesActuales.map(f =>
    `<div class="flex items-center gap-2"><i data-lucide="file-image" class="w-3.5 h-3.5"></i><span class="truncate">${f.name}</span></div>`
  ).join('');
  renderIcons();
}

$('btn-diagnosticar').addEventListener('click', () => {
  if (filesActuales.length === 0) {
    toast('Selecciona al menos una imagen');
    return;
  }
  enviarADiagnostico(filesActuales);
});

// ---------- Diagnóstico: envío al backend ----------
async function enviarADiagnostico(archivos) {
  modoActual = 'diagnostico';
  deshabilitarBotones(true);
  $('resultado-vacio').classList.add('hidden');
  $('resultado-panel').classList.add('hidden');
  $('resultado-panel').innerHTML = '';
  $('resultado-cargando').classList.remove('hidden');

  const formData = new FormData();
  const previews = [];
  for (const archivo of archivos) {
    formData.append('archivos', archivo, archivo.name || 'captura.jpg');
    previews.push({ nombre: archivo.name, dataURL: await fileADataURL(archivo) });
  }
  // Guardamos previews para poder pintarlas junto al resultado
  window._previewsActuales = previews;

  try {
    const resp = await fetch('/diagnosticar', { method: 'POST', body: formData });
    const data = await resp.json();
    $('resultado-cargando').classList.add('hidden');
    if (!resp.ok) {
      toast(data.detail || 'No se pudo diagnosticar');
      $('resultado-vacio').classList.remove('hidden');
      deshabilitarBotones(false);
      return;
    }
    if (data.status === 'listo') {
      mostrarResultadosDiagnostico(data.resultados);
      deshabilitarBotones(false);
      modoActual = null;
    }
    // Si status === 'iniciado', el resto llega por SSE ('diagnostico_final' + 'fin')
  } catch (err) {
    $('resultado-cargando').classList.add('hidden');
    $('resultado-vacio').classList.remove('hidden');
    toast('Error de conexión con el servidor');
    deshabilitarBotones(false);
  }
}

function mostrarResultadosDiagnostico(resultados) {
  const panel = $('resultado-panel');
  panel.innerHTML = '';
  const previews = window._previewsActuales || [];
  resultados.forEach((r, i) => {
    const preview = previews.find(p => p.nombre === r.archivo) || previews[i];
    panel.appendChild(renderResultadoCard(r, preview?.dataURL));
  });
  panel.classList.remove('hidden');
  $('resultado-vacio').classList.add('hidden');
  renderIcons();

  // Si autoguardar está activo, guarda directamente
  if (config.autoguardar) {
    resultados.forEach((r, i) => {
      const preview = previews.find(p => p.nombre === r.archivo) || previews[i];
      guardarEnHistorial(r, preview?.dataURL || '', 'No especificado', '');
    });
    toast('Guardado en historial');
  }
}

function renderResultadoCard(r, dataURL) {
  resultadoActual = { resultado: r, dataURL: dataURL || '' };
  const conf = (r.confianza != null) ? (r.confianza * 100) : 0;
  const paso = RIESGO_PASO[r.riesgo] || RIESGO_PASO.benigno;
  const card = document.createElement('div');
  card.className = `resultado-card riesgo-${r.riesgo}`;
  card.innerHTML = `
    <div class="p-4 flex gap-4">
      ${dataURL ? `<img src="${dataURL}" class="w-24 h-24 rounded-lg object-cover flex-shrink-0" />` : ''}
      <div class="flex-1 min-w-0">
        <div class="flex items-center gap-2 mb-1">
          <span class="badge-riesgo ${r.riesgo}">
            <i data-lucide="${r.riesgo === 'benigno' ? 'shield-check' : r.riesgo === 'premaligno' ? 'alert-triangle' : 'alert-octagon'}" class="w-3 h-3"></i>
            ${r.riesgo}
          </span>
          <span class="text-xs text-slate-400 truncate">${r.archivo || ''}</span>
        </div>
        <div class="text-lg font-semibold text-slate-900 dark:text-slate-100">${r.nombre}</div>
        <div class="text-sm text-slate-600 dark:text-slate-400 mt-0.5">${r.mensaje || ''}</div>
        ${r.confianza != null ? `
          <div class="mt-3">
            <div class="flex justify-between text-xs text-slate-500 mb-1">
              <span>Confianza del modelo</span>
              <span class="font-medium">${conf.toFixed(1)}%</span>
            </div>
            <div class="barra-confianza"><div class="barra-confianza-relleno" style="width: ${conf}%"></div></div>
          </div>` : ''}
      </div>
    </div>

    ${renderAdvertencia(r.advertencia)}

    ${renderTop3(r.top)}

    <div class="px-4 pb-4">
      <div class="paso-siguiente ${r.riesgo}">
        <i data-lucide="${paso.icon}" class="w-4 h-4 flex-shrink-0 mt-0.5"></i>
        <div>
          <div class="font-medium">${paso.titulo}</div>
          <div class="text-xs mt-0.5 opacity-90">${paso.texto}</div>
        </div>
      </div>
      <div class="flex gap-2 mt-3">
        <button class="btn btn-secondary btn-guardar-resultado" data-nombre="${(r.archivo || '').replace(/"/g, '&quot;')}">
          <i data-lucide="save" class="w-4 h-4"></i> Guardar en historial
        </button>
      </div>
    </div>
  `;
  card.querySelector('.btn-guardar-resultado').addEventListener('click', () => {
    resultadoActual = { resultado: r, dataURL: dataURL || '' };
    abrirModalGuardar();
  });
  return card;
}

function renderAdvertencia(adv) {
  if (!adv) return '';
  const alto = adv.nivel === 'alto';
  const icon = alto ? 'alert-octagon' : 'alert-circle';
  const cls  = alto ? 'advertencia-alta' : 'advertencia-media';
  const titulo = alto ? 'Atención: posible falso negativo' : 'Modelo con dudas';
  return `
    <div class="px-4">
      <div class="advertencia ${cls}">
        <i data-lucide="${icon}" class="w-5 h-5 flex-shrink-0 mt-0.5"></i>
        <div>
          <div class="font-semibold">${titulo}</div>
          <div class="text-xs mt-1 leading-relaxed opacity-95">${adv.mensaje}</div>
        </div>
      </div>
    </div>`;
}

function renderTop3(top) {
  if (!top || top.length === 0) return '';
  const filas = top.map((t, i) => {
    const pct = (t.confianza * 100);
    return `
      <div class="top-fila ${i === 0 ? 'top-fila-principal' : ''}">
        <div class="flex items-center gap-2 min-w-0 flex-1">
          <span class="top-rank">${i + 1}</span>
          <span class="badge-riesgo ${t.riesgo}" style="font-size:0.6rem;padding:0.1rem 0.35rem;">${t.riesgo}</span>
          <span class="text-sm truncate">${t.nombre}</span>
        </div>
        <div class="flex items-center gap-2 flex-shrink-0" style="width:140px;">
          <div class="barra-confianza flex-1"><div class="barra-confianza-relleno riesgo-${t.riesgo === 'benigno' ? 'benigno' : t.riesgo === 'premaligno' ? 'premaligno' : 'maligno'}-fill" style="width:${pct}%"></div></div>
          <span class="text-xs font-medium tabular-nums w-11 text-right">${pct.toFixed(1)}%</span>
        </div>
      </div>`;
  }).join('');
  return `
    <div class="px-4 pt-2 pb-3">
      <div class="text-[10px] uppercase tracking-wider text-slate-500 font-semibold mb-2">Top 3 predicciones</div>
      <div class="top-lista">${filas}</div>
    </div>`;
}

function fileADataURL(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result);
    reader.onerror = reject;
    reader.readAsDataURL(file);
  });
}

// ---------- Cámara ----------
const camaraVideo = $('camara-video');
const camaraCanvas = $('camara-canvas');
const camaraWrap = $('camara-wrap');
const selectorCamara = $('selector-camara');

async function abrirCamara(deviceId = null) {
  if (!navigator.mediaDevices?.getUserMedia) {
    toast('Este navegador no soporta cámara');
    return;
  }
  try {
    const constraints = {
      video: deviceId
        ? { deviceId: { exact: deviceId } }
        : { facingMode: { ideal: 'environment' }, width: { ideal: 1280 }, height: { ideal: 720 } },
      audio: false,
    };
    const stream = await navigator.mediaDevices.getUserMedia(constraints);
    streamCamara = stream;
    camaraVideo.srcObject = stream;
    camaraWrap.classList.remove('hidden');
    $('btn-abrir-camara').classList.add('hidden');
    await listarCamaras();
  } catch (err) {
    const map = {
      NotAllowedError: 'Permiso denegado para la cámara',
      NotFoundError:   'No se detectó cámara',
      NotReadableError: 'La cámara está en uso por otra app',
    };
    toast(map[err.name] || `Error: ${err.message || err.name}`);
  }
}

async function listarCamaras() {
  try {
    const devs = await navigator.mediaDevices.enumerateDevices();
    const cams = devs.filter(d => d.kind === 'videoinput');
    selectorCamara.innerHTML = cams.map((c, i) =>
      `<option value="${c.deviceId}">${c.label || `Cámara ${i + 1}`}</option>`).join('');
    if (cams.length > 1) selectorCamara.classList.remove('hidden');
  } catch {}
}

function cerrarCamara() {
  if (streamCamara) {
    streamCamara.getTracks().forEach(t => t.stop());
    streamCamara = null;
  }
  camaraVideo.srcObject = null;
  camaraWrap.classList.add('hidden');
  $('btn-abrir-camara').classList.remove('hidden');
  selectorCamara.classList.add('hidden');
}

async function capturarYDiagnosticar() {
  if (!camaraVideo.videoWidth) { toast('La cámara aún no está lista'); return; }

  // Flash visual
  const flash = $('camara-flash');
  flash.classList.add('activo');
  setTimeout(() => flash.classList.remove('activo'), 200);

  const vw = camaraVideo.videoWidth, vh = camaraVideo.videoHeight;
  let sx = 0, sy = 0, sw = vw, sh = vh;
  if (config.recorte) {
    const lado = Math.floor(Math.min(vw, vh) * 0.7);
    sx = Math.floor((vw - lado) / 2);
    sy = Math.floor((vh - lado) / 2);
    sw = sh = lado;
  }
  const salida = 512;
  camaraCanvas.width = salida;
  camaraCanvas.height = salida;
  camaraCanvas.getContext('2d').drawImage(camaraVideo, sx, sy, sw, sh, 0, 0, salida, salida);

  const blob = await new Promise(r => camaraCanvas.toBlob(r, 'image/jpeg', 0.92));
  if (!blob) { toast('No se pudo capturar'); return; }

  const nombre = `captura_${new Date().toISOString().replace(/[:.]/g, '-')}.jpg`;
  const file = new File([blob], nombre, { type: 'image/jpeg' });
  filesActuales = [file];
  actualizarListaArchivos();
  await enviarADiagnostico([file]);
}

$('btn-abrir-camara').addEventListener('click', () => abrirCamara());
$('btn-cerrar-camara').addEventListener('click', cerrarCamara);
$('btn-capturar').addEventListener('click', capturarYDiagnosticar);
selectorCamara.addEventListener('change', async () => {
  if (streamCamara) { streamCamara.getTracks().forEach(t => t.stop()); streamCamara = null; }
  await abrirCamara(selectorCamara.value);
});

// ---------- Modal guardar ----------
function abrirModalGuardar() {
  const sel = $('guardar-zona');
  sel.innerHTML = ZONAS.map(z => `<option value="${z}">${z}</option>`).join('');
  $('guardar-notas').value = '';
  $('modal-guardar').classList.remove('hidden');
}
function cerrarModales() {
  $('modal-guardar').classList.add('hidden');
  $('modal-detalle').classList.add('hidden');
}
$$('[data-cerrar-modal]').forEach(el => el.addEventListener('click', cerrarModales));

$('btn-confirmar-guardar').addEventListener('click', () => {
  if (!resultadoActual) return;
  guardarEnHistorial(
    resultadoActual.resultado,
    resultadoActual.dataURL,
    $('guardar-zona').value,
    $('guardar-notas').value.trim()
  );
  cerrarModales();
  toast('Guardado en historial');
});

function guardarEnHistorial(r, dataURL, zona, notas) {
  const lista = cargarHistorial();
  lista.unshift({
    id: uuid(),
    fecha: new Date().toISOString(),
    imagen: dataURL || '',
    archivo: r.archivo || '',
    riesgo: r.riesgo,
    nombre: r.nombre,
    mensaje: r.mensaje || '',
    confianza: r.confianza,
    zona: zona || 'No especificado',
    notas: notas || '',
  });
  guardarHistorial(lista);
  actualizarBadgeHistorial();
}

function actualizarBadgeHistorial() {
  const n = cargarHistorial().length;
  const badge = $('badge-historial');
  badge.textContent = n;
  badge.classList.toggle('hidden', n === 0);
}

// ---------- Historial ----------
function renderHistorial() {
  const lista = cargarHistorial();
  // Poblar filtro de zona con las que existan
  const zonas = [...new Set(lista.map(x => x.zona).filter(Boolean))];
  $('filtro-zona').innerHTML = `<option value="">Todas</option>` + zonas.map(z => `<option value="${z}">${z}</option>`).join('');

  const filtroR = $('filtro-riesgo').value;
  const filtroZ = $('filtro-zona').value;
  const filtroB = $('filtro-busqueda').value.toLowerCase().trim();

  const filtrada = lista.filter(x => {
    if (filtroR && x.riesgo !== filtroR) return false;
    if (filtroZ && x.zona !== filtroZ) return false;
    if (filtroB) {
      const bl = (x.notas + ' ' + x.nombre + ' ' + x.zona).toLowerCase();
      if (!bl.includes(filtroB)) return false;
    }
    return true;
  });

  const vacio = $('historial-vacio');
  const grid = $('historial-grid');
  if (filtrada.length === 0) {
    vacio.classList.remove('hidden');
    grid.classList.add('hidden');
    grid.innerHTML = '';
    return;
  }
  vacio.classList.add('hidden');
  grid.classList.remove('hidden');
  grid.innerHTML = filtrada.map(x => `
    <div class="hist-card" data-id="${x.id}">
      ${x.imagen ? `<img src="${x.imagen}" alt="" />` : `<div class="w-full aspect-square bg-slate-100 dark:bg-slate-800 flex items-center justify-center"><i data-lucide="image-off" class="w-8 h-8 text-slate-400"></i></div>`}
      <div class="hist-card-body">
        <div class="flex items-center justify-between mb-1">
          <span class="badge-riesgo ${x.riesgo}">${x.riesgo}</span>
          <span class="text-[10px] text-slate-400">${fmtFecha(x.fecha)}</span>
        </div>
        <div class="text-sm font-medium truncate">${x.nombre}</div>
        <div class="text-xs text-slate-500 mt-0.5 truncate">${x.zona}${x.notas ? ' · ' + x.notas : ''}</div>
      </div>
    </div>`).join('');
  grid.querySelectorAll('.hist-card').forEach(el => {
    el.addEventListener('click', () => abrirDetalle(el.dataset.id));
  });
  renderIcons();
}

$('filtro-riesgo').addEventListener('change', renderHistorial);
$('filtro-zona').addEventListener('change', renderHistorial);
$('filtro-busqueda').addEventListener('input', renderHistorial);

$('btn-limpiar-historial').addEventListener('click', () => {
  if (cargarHistorial().length === 0) { toast('El historial ya está vacío'); return; }
  if (confirm('¿Borrar todo el historial? Esta acción no se puede deshacer.')) {
    guardarHistorial([]);
    actualizarBadgeHistorial();
    renderHistorial();
    toast('Historial borrado');
  }
});

function abrirDetalle(id) {
  const x = cargarHistorial().find(h => h.id === id);
  if (!x) return;
  const conf = (x.confianza != null) ? (x.confianza * 100).toFixed(1) + '%' : '—';
  const paso = RIESGO_PASO[x.riesgo] || RIESGO_PASO.benigno;
  $('modal-body').innerHTML = `
    <div class="grid grid-cols-1 sm:grid-cols-5 gap-4">
      <div class="sm:col-span-2">
        ${x.imagen ? `<img src="${x.imagen}" class="preview-img" />` : '<div class="text-xs text-slate-400">Sin imagen</div>'}
      </div>
      <div class="sm:col-span-3">
        <span class="badge-riesgo ${x.riesgo}">${x.riesgo}</span>
        <h3 class="text-lg font-semibold mt-2">${x.nombre}</h3>
        <div class="text-xs text-slate-400 mt-0.5">${fmtFecha(x.fecha)}</div>
        <div class="text-sm text-slate-600 dark:text-slate-400 mt-3">${x.mensaje || ''}</div>
        <dl class="mt-3 text-sm space-y-1">
          <div class="flex justify-between"><dt class="text-slate-500">Zona</dt><dd>${x.zona}</dd></div>
          <div class="flex justify-between"><dt class="text-slate-500">Confianza</dt><dd>${conf}</dd></div>
          <div class="flex justify-between"><dt class="text-slate-500">Archivo</dt><dd class="truncate max-w-[60%]">${x.archivo || '—'}</dd></div>
        </dl>
        ${x.notas ? `<div class="mt-3"><div class="text-xs text-slate-500 uppercase tracking-wider mb-1">Notas</div><div class="text-sm">${x.notas}</div></div>` : ''}
        <div class="paso-siguiente ${x.riesgo} mt-4">
          <i data-lucide="${paso.icon}" class="w-4 h-4 flex-shrink-0 mt-0.5"></i>
          <div>
            <div class="font-medium">${paso.titulo}</div>
            <div class="text-xs mt-0.5 opacity-90">${paso.texto}</div>
          </div>
        </div>
        <div class="flex gap-2 mt-4">
          <button id="btn-eliminar-item" class="btn btn-danger">
            <i data-lucide="trash-2" class="w-4 h-4"></i> Eliminar
          </button>
        </div>
      </div>
    </div>`;
  $('modal-detalle').classList.remove('hidden');
  renderIcons();
  $('btn-eliminar-item').addEventListener('click', () => {
    if (confirm('¿Eliminar este diagnóstico?')) {
      const lista = cargarHistorial().filter(h => h.id !== id);
      guardarHistorial(lista);
      actualizarBadgeHistorial();
      cerrarModales();
      renderHistorial();
      toast('Diagnóstico eliminado');
    }
  });
}

// ---------- Exportar CSV ----------
$('btn-exportar-csv').addEventListener('click', () => {
  const lista = cargarHistorial();
  if (lista.length === 0) { toast('No hay datos que exportar'); return; }
  const filas = [
    ['Fecha', 'Riesgo', 'Clase', 'Zona', 'Confianza (%)', 'Notas'].join(','),
    ...lista.map(x => [
      new Date(x.fecha).toISOString(),
      x.riesgo,
      `"${(x.nombre || '').replace(/"/g, '""')}"`,
      `"${(x.zona || '').replace(/"/g, '""')}"`,
      x.confianza != null ? (x.confianza * 100).toFixed(1) : '',
      `"${(x.notas || '').replace(/"/g, '""')}"`,
    ].join(','))
  ].join('\n');
  const blob = new Blob([filas], { type: 'text/csv;charset=utf-8' });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = `diagnoskin_historial_${new Date().toISOString().slice(0, 10)}.csv`;
  a.click();
  toast('CSV descargado');
});

// ---------- Exportar PDF ----------
$('btn-exportar-pdf').addEventListener('click', () => {
  const lista = cargarHistorial();
  if (lista.length === 0) { toast('No hay datos que exportar'); return; }
  const { jsPDF } = window.jspdf;
  const doc = new jsPDF({ unit: 'mm', format: 'a4' });
  const W = doc.internal.pageSize.getWidth();
  let y = 15;

  doc.setFontSize(16);
  doc.setFont('helvetica', 'bold');
  doc.text('DiagnoSkin — Historial de diagnósticos', 15, y);
  y += 6;
  doc.setFontSize(9);
  doc.setFont('helvetica', 'normal');
  doc.setTextColor(120);
  doc.text(`Generado: ${new Date().toLocaleString('es-PE')}`, 15, y);
  y += 4;
  doc.text('Documento orientativo. No reemplaza el diagnóstico de un profesional de la salud.', 15, y);
  y += 8;
  doc.setTextColor(0);

  lista.forEach((x, i) => {
    if (y > 250) { doc.addPage(); y = 15; }
    doc.setDrawColor(200);
    doc.line(15, y, W - 15, y);
    y += 5;
    doc.setFontSize(11);
    doc.setFont('helvetica', 'bold');
    doc.text(`${i + 1}. ${x.nombre}`, 15, y);
    doc.setFont('helvetica', 'normal');
    doc.setFontSize(9);
    doc.setTextColor(120);
    doc.text(x.riesgo.toUpperCase(), W - 15, y, { align: 'right' });
    y += 5;
    doc.setTextColor(0);
    if (x.imagen) {
      try { doc.addImage(x.imagen, 'JPEG', 15, y, 30, 30); } catch {}
    }
    const xInfo = 50;
    doc.setFontSize(9);
    doc.text(`Fecha: ${fmtFecha(x.fecha)}`, xInfo, y + 4);
    doc.text(`Zona: ${x.zona}`, xInfo, y + 9);
    doc.text(`Confianza: ${x.confianza != null ? (x.confianza * 100).toFixed(1) + '%' : '—'}`, xInfo, y + 14);
    if (x.notas) {
      const notas = doc.splitTextToSize(`Notas: ${x.notas}`, W - xInfo - 20);
      doc.text(notas, xInfo, y + 19);
    }
    y += 34;
  });

  doc.save(`diagnoskin_historial_${new Date().toISOString().slice(0, 10)}.pdf`);
  toast('PDF descargado');
});

// ---------- Comparar ----------
let comparadorA = null, comparadorB = null;
$('comparar-a').addEventListener('change', async (e) => {
  if (!e.target.files[0]) return;
  comparadorA = e.target.files[0];
  $('comparar-a-preview').innerHTML = `<img src="${await fileADataURL(comparadorA)}" class="preview-img" />`;
});
$('comparar-b').addEventListener('change', async (e) => {
  if (!e.target.files[0]) return;
  comparadorB = e.target.files[0];
  $('comparar-b-preview').innerHTML = `<img src="${await fileADataURL(comparadorB)}" class="preview-img" />`;
});

$('btn-comparar').addEventListener('click', async () => {
  if (!comparadorA || !comparadorB) { toast('Elige ambas imágenes'); return; }
  $('btn-comparar').disabled = true;
  $('comparar-resultado').innerHTML = `
    <div class="card"><div class="card-body text-center py-8">
      <div class="inline-block w-6 h-6 border-2 border-brand-700 border-t-transparent rounded-full animate-spin"></div>
      <div class="text-sm text-slate-500 mt-2">Analizando ambas imágenes…</div>
    </div></div>`;

  try {
    const [rA, rB] = await Promise.all([
      diagnosticarUna(comparadorA),
      diagnosticarUna(comparadorB),
    ]);
    if (!rA || !rB) throw new Error('Fallo');
    const dA = await fileADataURL(comparadorA);
    const dB = await fileADataURL(comparadorB);

    $('comparar-resultado').innerHTML = `
      <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
        ${renderMiniResultado('Antes', rA, dA)}
        ${renderMiniResultado('Ahora', rB, dB)}
      </div>
      ${renderComparativa(rA, rB)}`;
    renderIcons();
  } catch {
    toast('Error al analizar');
    $('comparar-resultado').innerHTML = '';
  } finally {
    $('btn-comparar').disabled = false;
  }
});

async function diagnosticarUna(file) {
  const fd = new FormData();
  fd.append('archivos', file, file.name);
  const resp = await fetch('/diagnosticar', { method: 'POST', body: fd });
  if (!resp.ok) return null;
  const data = await resp.json();
  return data.status === 'listo' ? data.resultados[0] : null;
}

function renderMiniResultado(etiqueta, r, dataURL) {
  const conf = r.confianza != null ? (r.confianza * 100).toFixed(1) + '%' : '—';
  return `
    <div class="resultado-card riesgo-${r.riesgo}">
      <div class="p-4">
        <div class="text-[10px] font-semibold uppercase tracking-wider text-slate-500 mb-2">${etiqueta}</div>
        <img src="${dataURL}" class="preview-img mb-3" />
        <span class="badge-riesgo ${r.riesgo}">${r.riesgo}</span>
        <div class="text-base font-semibold mt-2">${r.nombre}</div>
        <div class="text-xs text-slate-500 mt-1">Confianza: ${conf}</div>
      </div>
    </div>`;
}

function renderComparativa(a, b) {
  const cambio = a.nombre === b.nombre
    ? { icon: 'check-circle-2', color: 'benigno', txt: 'La clasificación se mantiene igual entre ambas imágenes.' }
    : { icon: 'alert-triangle', color: 'premaligno', txt: `Cambio detectado: de "${a.nombre}" a "${b.nombre}". Se recomienda evaluación dermatológica.` };
  const escalado = { benigno: 0, premaligno: 1, maligno: 2 };
  const evolucion = escalado[b.riesgo] - escalado[a.riesgo];
  const evoluciones = {
    '-2': 'Mejora significativa aparente en el riesgo estimado.',
    '-1': 'Leve mejora aparente en el riesgo estimado.',
    '0':  'Mismo nivel de riesgo estimado.',
    '1':  'Aumento en el riesgo estimado. Considera evaluación clínica.',
    '2':  'Aumento significativo del riesgo estimado. Consulta dermatológica prioritaria.',
  };
  return `
    <div class="paso-siguiente ${cambio.color} mt-4">
      <i data-lucide="${cambio.icon}" class="w-5 h-5 flex-shrink-0 mt-0.5"></i>
      <div>
        <div class="font-medium">${cambio.txt}</div>
        <div class="text-xs mt-1 opacity-90">${evoluciones[String(evolucion)]}</div>
      </div>
    </div>`;
}

// ---------- Guía ----------
function renderGuia() {
  const clases = $('guia-clases');
  clases.innerHTML = Object.entries(CLASES_INFO).map(([code, info]) => `
    <div class="clase-item">
      <div class="clase-item-head">
        <span class="badge-riesgo ${info.riesgo}">${info.riesgo}</span>
        <span class="clase-item-code">${code}</span>
        <span class="clase-item-nombre">${info.nombre}</span>
      </div>
      <div class="clase-item-desc">${info.desc}</div>
    </div>`).join('');

  const faq = $('guia-faq');
  faq.innerHTML = FAQ.map(f => `
    <div class="faq-item">
      <div class="faq-q">
        <span>${f.q}</span>
        <i data-lucide="chevron-right" class="w-4 h-4 caret"></i>
      </div>
      <div class="faq-a">${f.a}</div>
    </div>`).join('');
  faq.querySelectorAll('.faq-item').forEach(el => {
    el.querySelector('.faq-q').addEventListener('click', () => el.classList.toggle('abierto'));
  });
  renderIcons();
}

// ---------- Configuración ----------
$('config-tema').addEventListener('change', (e) => {
  config.tema = e.target.checked ? 'oscuro' : 'claro';
  guardarConfig();
  aplicarTema();
});
$('config-recorte').addEventListener('change', (e) => {
  config.recorte = e.target.checked; guardarConfig();
});
$('config-autoguardar').addEventListener('change', (e) => {
  config.autoguardar = e.target.checked; guardarConfig();
});
$('btn-reset-todo').addEventListener('click', () => {
  if (confirm('¿Borrar historial y preferencias?')) {
    localStorage.removeItem(STORAGE_KEY);
    localStorage.removeItem(CONFIG_KEY);
    config = cargarConfig();
    aplicarTema();
    actualizarBadgeHistorial();
    toast('Todo restablecido');
  }
});

// ---------- Init ----------
function init() {
  aplicarTema();
  $('config-recorte').checked = config.recorte;
  $('config-autoguardar').checked = config.autoguardar;
  actualizarBadgeHistorial();
  const vista = (location.hash || '#diagnostico').slice(1);
  navegar(vista);
  renderIcons();
}
init();