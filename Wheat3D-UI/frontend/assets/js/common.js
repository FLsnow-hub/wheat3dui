export const $ = (query, root = document) => root.querySelector(query)
export const $$ = (query, root = document) => [...root.querySelectorAll(query)]
export const main = $('#main')
export const page = document.body.dataset.page
export const params = new URLSearchParams(location.search)
export const esc = (value) =>
  String(value ?? '').replace(
    /[&<>"']/g,
    (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c],
  )
export const fmt = (n, digits = 2) =>
  n == null || !Number.isFinite(+n) ? '—' : (+n).toLocaleString('zh-CN', { maximumFractionDigits: digits })
export const icon = (name, size = 18) =>
  `<svg class="icon" width="${size}" height="${size}" aria-hidden="true"><use href="assets/vendor/icons.svg#${name}"/></svg>`
export const iconButton = (name, label, attrs = '') =>
  `<button type="button" class="icon-btn" title="${label}" aria-label="${label}" ${attrs}>${icon(name)}</button>`
export const base = window.WHEAT3D_API_BASE_URL || ''
export const read = (key, fallback = null) => {
  try {
    return JSON.parse(localStorage.getItem(key)) ?? fallback
  } catch {
    return fallback
  }
}
export function save(key, value) {
  try {
    localStorage.setItem(key, value)
  } catch {
    /* Deep links work without browser storage. */
  }
}
export function taskId() {
  if (params.has('task')) return params.get('task')
  try {
    return localStorage.getItem('wheat3dBackendTaskId') || read('wheat3dBackendTask')?.taskId || ''
  } catch {
    return ''
  }
}
export function selectTask(task) {
  save('wheat3dBackendTaskId', task.taskId)
  save('wheat3dBackendTask', JSON.stringify(task))
}
export function clearTask() {
  try {
    for (const key of [
      'wheat3dBackendTaskId',
      'wheat3dBackendTask',
      'wheat3dFrontendProcessConfig',
      'wheat3dBackendProcessResult',
      'wheat3d_current_task',
      'wheat3d_current_config',
      'wheat3d_current_result',
      'wheat3d_uploaded_pointcloud',
    ])
      localStorage.removeItem(key)
  } catch {}
}
export const taskLink = (target, id) => target + '.html' + (id ? '?task=' + encodeURIComponent(id) : '')
export const taskURL = (id) => '/api/tasks/' + encodeURIComponent(id)
export const post = (body) => ({
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(body),
})
export async function request(url, options = {}) {
  const res = await fetch(base + url, { cache: 'no-store', ...options })
  if (!res.ok) {
    const data = await res.json().catch(() => ({}))
    const msg = Array.isArray(data.detail) ? data.detail.map((e) => e.msg).join('、') : data.detail
    throw Object.assign(new Error(msg || data.message || '加载失败，请稍后重试'), { status: res.status })
  }
  return res
}
export async function api(url, options) {
  const res = await request(url, options)
  const data = await res.json()
  if (data.success === false) throw new Error(data.message || '请检查输入数据')
  return data
}
export function download(blob, name) {
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  a.download = name
  document.body.append(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(a.href), 60000)
}
export function loading(button, label) {
  const old = button.innerHTML
  button.disabled = true
  button.setAttribute('aria-busy', 'true')
  button.innerHTML = `<span class="spin"></span>${esc(label)}`
  return () => {
    button.disabled = false
    button.removeAttribute('aria-busy')
    button.innerHTML = old
  }
}
let toastId
export function toast(message, error = false) {
  let el = $('#notification')
  if (!el) {
    el = document.createElement('div')
    el.id = 'notification'
    el.setAttribute('role', 'status')
    document.body.append(el)
  }
  el.innerHTML = icon(error ? 'circle-alert' : 'circle-check') + esc(message)
  el.className = 'show' + (error ? ' problem' : '')
  clearTimeout(toastId)
  toastId = setTimeout(() => (el.className = ''), 3600)
}
export function dialog(body, title, classes = '') {
  const modal = document.createElement('dialog')
  modal.className = classes
  modal.setAttribute('aria-label', title)
  modal.innerHTML = `<div class="dialog-top"><h2>${esc(title)}</h2>${iconButton('x', '关闭', 'data-close')}</div>${body}`
  document.body.append(modal)
  modal.addEventListener('click', (e) => {
    if (e.target.closest('[data-close]') || (e.target === modal && !inside(modal, e))) modal.close()
  })
  modal.addEventListener('close', () => modal.remove(), { once: true })
  modal.showModal()
  return modal
}
function inside(el, e) {
  const r = el.getBoundingClientRect()
  return e.clientX >= r.left && e.clientX <= r.right && e.clientY >= r.top && e.clientY <= r.bottom
}
export function confirmAction(title, message, label, danger = false) {
  return new Promise((resolve) => {
    const modal = dialog(
      `<p class="modal-text">${esc(message)}</p>
      <form method="dialog" class="dialog-actions">
        <button autofocus class="btn" value="no">取消</button>
        <button class="btn ${danger ? 'danger' : 'primary'}" value="yes">${esc(label)}</button>
      </form>`,
      title,
    )
    modal.addEventListener('close', () => resolve(modal.returnValue === 'yes'), { once: true })
  })
}

export const samples = [
  {
    code: 'A',
    variety: '济麦22',
    plot: '地块A-3号田',
    collectDate: '2026-03-18',
    stage: '拔节期',
    pointCount: 12963,
  },
  {
    code: 'B',
    variety: '山农麦6号',
    plot: '地块B-2号田',
    collectDate: '2026-04-06',
    stage: '孕穗期',
    pointCount: 15074,
  },
  {
    code: 'C',
    variety: '烟农1212',
    plot: '地块C-1号田',
    collectDate: '2026-05-12',
    stage: '灌浆期',
    pointCount: 25225,
  },
].map((s) => ({
  ...s,
  fileName: 'wheat_sample_' + s.code + '_raw.ply',
  note: '模拟点云示例 ' + s.code + '，用于功能演示。',
}))
export const samplePath = (s) => 'assets/samples/' + s.fileName
export const thumb = (s) => `<span class="thumb stage-${s.code}" aria-hidden="true"></span>`
export const fileTitle = (t) => t.originalFileName || t.savedFileName || t.taskId
export const state = (t) =>
  t.parseStatus === 'failed' ? 'failed' : t.status === 'processed' ? 'processed' : 'uploaded'
export const badge = (t) =>
  `<span class="status ${state(t)}">${{ processed: '已处理', uploaded: '待处理', failed: '解析失败' }[state(t)]}</span>`
export const newButton = `<a href="upload.html" class="btn primary">${icon('plus')}新建分析</a>`
export const titleBar = (title, actions = '', meta = '') => `<div class="titlebar">
  <div><h1>${title}</h1>${meta}</div><div class="actions">${actions}</div></div>`
export const descriptionList = (entries) =>
  `<dl class="meta-list">${entries
    .map(([key, val]) => `<div><dt>${key}</dt><dd>${esc(val ?? '—')}</dd></div>`)
    .join('')}</dl>`
export const empty = (symbol, title, message = '', actions = '') =>
  `<div class="empty"><span>${icon(symbol, 29)}</span><h3>${esc(title)}</h3>${message ? `<p>${esc(message)}</p>` : ''}
  ${actions ? `<div class="actions">${actions}</div>` : ''}</div>`
export const stages = ['苗期', '分蘖期', '拔节期', '孕穗期', '抽穗期', '开花期', '灌浆期', '成熟期']
export const flow = (id = '', done = false) =>
  `<ol class="flow" aria-label="分析流程">${[
    ['upload', '上传数据'],
    ['config', '处理配置'],
    ['result', '结果分析'],
    ['export', '报告导出'],
  ]
    .map(([target, label], i) => {
      const current = target === page
      const linked = !current && (target === 'upload' || (id && (target === 'config' || done)))
      return `<li ${current ? 'aria-current="step"' : ''}>
    <${linked ? 'a href="' + taskLink(target, target === 'upload' ? '' : id) + '"' : 'span'}><b>${i + 1}</b>${label}</${linked ? 'a' : 'span'}></li>`
    })
    .join('')}</ol>`

export async function currentTask(title) {
  const id = taskId()
  if (id) {
    try {
      const task = await api(taskURL(id))
      selectTask(task)
      return task
    } catch (err) {
      if (err.status === 404) {
        try {
          if (localStorage.getItem('wheat3dBackendTaskId') === id) clearTask()
        } catch {}
      } else {
        main.innerHTML =
          titleBar(title) +
          `<section class="panel">${empty(
            'circle-alert',
            '任务加载失败',
            err.message,
            '<button class="btn" id="retry">重新加载</button><a href="task.html" class="btn primary">选择任务</a>',
          )}</section>`
        $('#retry').onclick = () => location.reload()
        return
      }
    }
  }
  const choices = {
    config: ['sliders-horizontal', '选择要处理的点云'],
    result: ['chart-no-axes-combined', '选择要查看的样本'],
    export: ['file-chart-column', '选择要导出的任务'],
  }
  const [symbol, prompt] = choices[page]
  main.innerHTML =
    titleBar(title) +
    `<section class="panel waiting">${empty(
      symbol,
      prompt,
      id ? '原任务已移除或过期，请选择其他任务。' : '',
      `<a class="btn" href="task.html">${icon('folder')}任务中心</a>${newButton}`,
    )}
    <div class="suggestions"></div></section>`
  let recent = []
  try {
    recent = (await api('/api/tasks')).tasks.filter((t) => state(t) !== 'failed').slice(0, 4)
  } catch {
    showService(false)
  }
  if (recent.length) {
    $('.suggestions').innerHTML = `<div class="split-label">最近任务</div>
      ${recent
        .map(
          (item) => `<a class="resume" href="${taskLink(page, item.taskId)}">
      ${icon('file-box', 22)}<span><b>${esc(fileTitle(item))}</b><small>${esc([item.variety, item.stage, item.createdAt].join(' · '))}</small></span>
      ${badge(item)}${icon('chevron-right', 16)}</a>`,
        )
        .join('')}`
  } else {
    $('.suggestions').innerHTML =
      `<div class="split-label">用模拟样本新建任务</div><div class="sample-buttons">
      ${samples
        .map(
          (s) => `<a href="upload.html?sample=${s.code}">${thumb(s)}
      <span><b>样本 ${s.code}</b><small>${s.stage}</small></span></a>`,
        )
        .join('')}</div>`
  }
}

const pages = [
  ['index', '工作台', 'layout-grid'],
  ['upload', '数据上传', 'cloud-upload'],
  ['task', '任务中心', 'folder'],
  ['config', '处理配置', 'sliders-horizontal'],
  ['result', '结果分析', 'chart-column'],
  ['compare', '多样本对比', 'git-compare-arrows'],
  ['export', '报告导出', 'file-chart-column'],
]
function header() {
  $('#site').innerHTML = `<div class="container topbar">
    <a href="index.html" class="brand"><img src="assets/img/mark.svg" width="39" height="39" alt="">麦穗智维</a>
    <nav id="nav" aria-label="主导航">${pages
      .map(
        ([target, name, symbol]) =>
          `<a href="${target}.html" ${page === target ? 'aria-current="page"' : ''}>${icon(symbol)}${name}</a>`,
      )
      .join('')}</nav>
    <div class="top-tools">
      ${iconButton('circle-question-mark', '使用指南', 'id="help"')}
      <span class="divider"></span>
      <button id="w3dAiFab" type="button" aria-haspopup="dialog">${icon('sparkles', 18)}AI 助手</button>
      ${iconButton('menu', '导航菜单', 'id="menu" aria-expanded="false" aria-controls="nav"')}
    </div>
  </div>`
  function toggle(open) {
    $('#nav').classList.toggle('expanded', open)
    $('#menu').setAttribute('aria-expanded', String(open))
    $('#menu').innerHTML = icon(open ? 'x' : 'menu', 22)
  }
  $('#menu').onclick = () => toggle(!$('#nav').classList.contains('expanded'))
  document.addEventListener('click', (e) => {
    if (!e.target.closest('#menu,#nav') && $('#nav.expanded')) toggle(false)
  })
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && $('#nav.expanded')) {
      toggle(false)
      $('#menu').focus()
    }
  })
  document.addEventListener('focusin', (e) => {
    if (!e.target.closest('.topbar') && $('#nav.expanded')) toggle(false)
  })
  $('#help').onclick = guide
  $$('#nav a').forEach((link) => link.addEventListener('click', () => toggle(false)))
  $('#w3dAiFab').onclick = async () => {
    const { openAssistant } = await import('./assistant.js')
    openAssistant()
  }
}
export function guide() {
  dialog(
    `<div class="help-steps">${[
      [
        'cloud-upload',
        '上传点云',
        '拖入 PLY、XYZ 或 PCD 文件，或选择模拟样本。按采集设置确认坐标单位和高度轴。',
      ],
      ['sliders-horizontal', '设置处理参数', '先试用默认配置。若叶片边缘损失较大，降低去噪强度或减小体素。'],
      ['rotate-3d', '查看三维结果', '拖动旋转，滚轮或双指缩放。键盘聚焦视图后可用方向键旋转，按 0 复位。'],
      [
        'git-compare-arrows',
        '对比与导出',
        '在任务中心勾选 2 至 8 个样本。可导出对比表，也可单独下载某次分析的结果。',
      ],
    ]
      .map(
        ([symbol, title, detail]) =>
          `<div>${icon(symbol, 22)}<div><h3>${title}</h3><p>${detail}</p></div></div>`,
      )
      .join('')}</div>
  <div class="dialog-actions"><a href="upload.html?sample=A" class="btn">试用示例</a>${newButton}</div>`,
    '使用指南',
  )
}
export function showService(ok) {
  $('#service').innerHTML = `<i class="${ok ? 'online' : ''}"></i>${ok ? '分析服务在线' : '分析服务未连接'}`
}
header()
window.addEventListener('pageshow', (e) => {
  if (e.persisted && page !== 'upload') location.reload()
})
