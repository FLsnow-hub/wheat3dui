import {
  $,
  $$,
  main,
  icon,
  titleBar,
  flow,
  api,
  post,
  currentTask,
  esc,
  fmt,
  fileTitle,
  descriptionList,
  taskLink,
  loading,
  save,
  read,
  badge,
  state,
  empty,
  newButton,
  confirmAction,
} from './common.js'
import { mountViewer, taskCloud } from './viewer.js'

const title = '点云处理配置'
const t = await currentTask(title)
if (t && state(t) === 'failed') {
  main.innerHTML =
    titleBar(title) +
    `<section class="panel">${empty('circle-alert', '点云解析失败', t.parseMessage, newButton)}</section>`
} else if (t) setup()

function setup() {
  const raw = t.coordinateUnit === 'unitless',
    unit = raw ? '坐标单位' : 'mm'
  const radius = raw ? 'rorRadiusRaw' : 'rorRadiusMm',
    voxel = raw ? 'voxelSizeRaw' : 'voxelSizeMm'
  const defaults = {
    denoise: true,
    denoiseMethod: 'statistical',
    denoiseStrength: 'mid',
    sorNeighbors: 20,
    sorStdRatio: 2,
    rorMinPoints: 8,
    rorRadiusMm: 10,
    rorRadiusRaw: 0.01,
    downsample: true,
    downsampleMethod: 'voxel',
    downsampleLevel: 'mid',
    voxelSizeMm: 3,
    voxelSizeRaw: 0.003,
    uniformEveryKPoints: 2,
    completion: false,
  }
  // These optional research settings are browser notes, separate from Open3D's parameters.
  const recordKey = 'wheat3d_options_' + t.taskId
  const notes = {
    segment: false,
    segmentationMode: 'ground_bg',
    segmentStrict: 'mid',
    ransacThreshold: 0.01,
    clusterEps: 0.02,
    phenotypePackage: 'standard',
    phenotypeUnit: 'cm',
    heightMode: 'percentile',
    densityMode: 'voxel',
    targetPoints: 30000,
    completionPoints: 4096,
    completionIterations: 8,
  }
  const methods = {
    segmentationMode: { ground_bg: '地面 / 背景剔除', plant_extract: '植株区域提取', instance: '分株分割' },
    segmentStrict: { low: '宽松', mid: '均衡', high: '严格' },
    phenotypePackage: { basic: '基础', standard: '标准', full: '完整' },
    phenotypeUnit: { mm: '毫米', cm: '厘米', m: '米' },
    heightMode: { percentile: 'P5–P95', minmax: '极值高差' },
    densityMode: { voxel: '体素占比', knn: 'kNN 局部密度' },
    denoiseMethod: { statistical: '统计离群点移除 (SOR)', radius: '半径离群点移除 (ROR)' },
    denoiseStrength: { low: '轻度', mid: '标准', high: '强力' },
    downsampleMethod: { voxel: '体素网格 (Voxel)', uniform: '均匀采样 (Uniform)' },
    downsampleLevel: { fine: '精细', mid: '均衡', coarse: '精简' },
  }
  const select = (key, label) =>
    `<label>${label}<select id="${key}" name="${key}">${Object.entries(methods[key])
      .map(([id, name]) => `<option value="${id}">${name}</option>`)
      .join('')}</select></label>`
  const num = (key, label, min, max, step = 1) =>
    `<label>${label}<input type="number" required id="${key}" name="${key}" min="${min}" max="${max}" step="${step}"></label>`
  const toggle = (key, heading, detail, symbol) => `<div class="module-head">
    <span>${icon(symbol, 22)}</span><div><h2>${heading}</h2><p>${detail}</p></div>
    <input type="checkbox" class="toggle" id="m_${key}" name="${key}" role="switch" aria-label="${heading}">
  </div>`
  main.innerHTML =
    titleBar(title, flow(t.taskId, !!t.processedSummary)) +
    `
    <form class="work-grid" id="config">
    <div class="stack">
      <section class="panel pad">
        ${toggle('denoise', '点云去噪', '剔除孤立点和异常坐标', 'chart-scatter')}
        <div data-settings="denoise">
          <div class="fields">${select('denoiseMethod', '去噪算法')}${select('denoiseStrength', '强度预设')}</div>
          <div class="fields" data-method="statistical">${num('sorNeighbors', '邻域点数', 3, 500)}${num('sorStdRatio', '标准差倍数', 0.01, 20, 'any')}</div>
          <div class="fields" data-method="radius">${num('rorMinPoints', '最少邻居数', 1, 500)}${num(radius, '搜索半径 (' + unit + ')', 0.000001, raw ? 1000 : 1000000, 'any')}</div>
        </div>
      </section>
      <section class="panel pad">
        ${toggle('downsample', '下采样', '精简密集点，保留植株轮廓', 'layers')}
        <div data-settings="downsample">
          <div class="fields">${select('downsampleMethod', '采样方法')}${select('downsampleLevel', '精度预设')}</div>
          <div class="fields" data-method="voxel">${num(voxel, '体素边长 (' + unit + ')', 0.000001, raw ? 1000 : 1000000, 'any')}
            <small>体素越大，保留点越少。检查叶尖和穗部时可减小体素。</small></div>
          <div class="fields" data-method="uniform">${num('uniformEveryKPoints', '采样间隔', 1, 10000)}<small>每隔指定点数保留一个点。</small></div>
        </div>
      </section>
      <section class="panel pad extra">
        <div class="module-head"><span>${icon('ruler', 21)}</span><div><h2>表型提取</h2><p>株高、冠层宽度、几何体积、点云密度</p></div><b class="status">自动计算</b></div>
        ${toggle('completion', '自监督点云补全', '<span id="modelState">正在检测 WheatPC-SSL…</span>', 'scan-box')}
        <details class="notes">
          <summary>扩展参数记录</summary>
          <div class="notice">${icon('info', 16)}这些选项仅在本机保存，供实验记录使用。当前计算仍按上方处理配置执行。</div>
          <div class="fields">
            <label><input type="checkbox" name="segment" id="m_segment"> 计划进行分割</label>
            ${num('targetPoints', '目标点数', 100, 10000000)}
            ${select('segmentationMode', '分割方式')}${select('segmentStrict', '分割强度')}
            ${num('ransacThreshold', 'RANSAC 阈值', 0.001, 0.1, 'any')}${num('clusterEps', '聚类半径', 0.005, 0.2, 'any')}
            ${num('completionPoints', '补全点数', 1024, 65536)}${num('completionIterations', '补全迭代次数', 1, 50)}
            ${select('phenotypePackage', '表型参数集')}${select('phenotypeUnit', '长度单位')}
            ${select('heightMode', '高度估算')}${select('densityMode', '密度估算')}
          </div>
        </details>
      </section>
    </div>
    <aside class="panel pad summary">
      <div class="row-between"><h2>当前样本</h2><a class="text-link" href="task.html">切换任务 ${icon('chevron-right', 15)}</a></div>
      <div id="raw" class="preview-area"></div>
      <div class="file-line">${icon('file-box')}<b>${esc(fileTitle(t))}</b>${badge(t)}</div>
      ${descriptionList([
        ['样本标签', [t.variety, t.plot, t.stage].filter(Boolean).join(' / ')],
        ['采集日期', t.collectDate],
        ['原始点数', fmt(t.pointCount)],
        ['坐标单位 / 高度轴', t.coordinateUnit + ' / ' + t.verticalAxis],
      ])}
      <div id="modules"></div>
      <div class="commit"><div id="runMsg" class="error" role="alert"></div>
        <button class="btn primary wide" id="runBtn">${icon('play', 17)}${t.processedSummary ? '重新分析' : '开始分析'}</button>
      </div>
      <div class="below"><button type="button" id="reset" class="text-link quiet">${icon('rotate-ccw', 15)}恢复默认</button>
      ${t.processedSummary ? `<a class="text-link" href="${taskLink('result', t.taskId)}">已有结果 ${icon('arrow-right', 15)}</a>` : ''}</div>
    </aside></form>`
  mountViewer($('#raw'), { compact: true }).show([{ label: '原始点云', cloud: taskCloud(t) }])
  const form = $('#config'),
    f = form.elements
  function fill(settings) {
    const all = { ...notes, ...defaults }
    for (const key in all) {
      const val = settings[key] ?? all[key]
      if (typeof all[key] === 'boolean') f[key].checked = val
      else if (f[key]) f[key].value = val
    }
    update()
  }
  function update() {
    $$('[data-settings]').forEach((group) => {
      const name = group.dataset.settings
      group.hidden = !f[name].checked
      $$('[data-method]', group).forEach(
        (row) => (row.hidden = f[name + 'Method'].value !== row.dataset.method),
      )
      $$('input,select', group).forEach((el) => (el.disabled = !!el.closest('[hidden]')))
    })
    const active = []
    if (f.denoise.checked) active.push(f.denoiseMethod.value === 'radius' ? 'ROR 去噪' : 'SOR 去噪')
    if (f.downsample.checked) active.push(f.downsampleMethod.value === 'voxel' ? '体素采样' : '均匀采样')
    if (f.completion.checked) active.push('模型补全')
    active.push('表型提取')
    $('#modules').innerHTML = active.join(icon('chevron-right', 14))
    $('#runMsg').textContent = ''
  }
  f.completion.disabled = true
  const previous = read('wheat3dFrontendProcessConfig')
  fill({
    ...t.processConfig,
    ...(previous?.taskId === t.taskId ? previous : {}),
    ...read(recordKey),
    completion: false,
  })
  function saveNotes() {
    const values = Object.fromEntries(
      Object.keys(notes).map((key) => [
        key,
        f[key].type === 'checkbox'
          ? f[key].checked
          : f[key].type === 'number'
            ? Number(f[key].value)
            : f[key].value,
      ]),
    )
    save(recordKey, JSON.stringify(values))
    return values
  }
  api('/api/completion/status')
    .then((model) => {
      $('#modelState').textContent = model.ready
        ? 'WheatPC-SSL 已就绪'
        : 'WheatPC-SSL 未就绪，需安装 PyTorch 并加载训练权重'
      f.completion.disabled = !model.ready
      f.completion.checked = !!(model.ready && t.processConfig?.completion)
      update()
    })
    .catch(() => ($('#modelState').textContent = '补全服务暂不可用'))
  $('#reset').onclick = () => {
    fill(defaults)
    saveNotes()
  }
  form.onchange = (e) => {
    if (e.target.closest('.notes') && e.target.validity.valid) saveNotes()
    if (e.target === f.denoiseStrength) {
      const n = ['low', 'mid', 'high'].indexOf(e.target.value)
      f.sorStdRatio.value = [3, 2, 1.2][n]
      f.rorMinPoints.value = [4, 8, 12][n]
    }
    if (e.target === f.downsampleLevel) {
      const n = ['fine', 'mid', 'coarse'].indexOf(e.target.value)
      f[voxel].value = [1.5, 3, 6][n] * (raw ? 0.001 : 1)
      f.uniformEveryKPoints.value = [1, 2, 4][n]
    }
    update()
  }
  form.onsubmit = async (e) => {
    e.preventDefault()
    if (
      t.processedSummary &&
      !(await confirmAction('重新分析这个任务？', '本次处理会替换已有分析结果。原始点云将保留。', '重新分析'))
    )
      return
    const payload = { ...defaults, taskId: t.taskId }
    for (const key in defaults) {
      if (!f[key] || f[key].disabled) continue
      payload[key] =
        f[key].type === 'checkbox'
          ? f[key].checked
          : f[key].type === 'number'
            ? Number(f[key].value)
            : f[key].value
    }
    const done = loading($('#runBtn'), '正在处理点云…')
    form.inert = true
    $('#runMsg').textContent = ''
    try {
      const result = await api('/api/process', post(payload))
      save('wheat3dBackendProcessResult', JSON.stringify(result))
      save(
        'wheat3dFrontendProcessConfig',
        JSON.stringify({
          ...payload,
          ...saveNotes(),
          complete: payload.completion,
          completionModel: 'wheatpc_ssl',
          completionQuality: 'trained',
          phenotype: true,
        }),
      )
      let extra = ''
      if (payload.completion) {
        $('#runBtn').textContent = '正在补全点云…'
        try {
          await api('/api/completion/run', post({ taskId: t.taskId }))
          extra = '&view=completed'
        } catch {
          extra = '&completion=failed'
        }
      }
      location.assign(taskLink('result', t.taskId) + extra)
    } catch (err) {
      form.inert = false
      done()
      $('#runMsg').textContent = err.message
      $('#runMsg').scrollIntoView({ block: 'nearest' })
    }
  }
}
