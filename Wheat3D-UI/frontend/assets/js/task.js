import {
  $,
  $$,
  main,
  icon,
  iconButton,
  titleBar,
  api,
  esc,
  fmt,
  fileTitle,
  descriptionList,
  taskLink,
  taskURL,
  taskId,
  clearTask,
  badge,
  state,
  empty,
  newButton,
  toast,
  confirmAction,
  save,
  read,
  showService,
  dialog,
} from './common.js'

let tasks = [],
  filtered = [],
  page = 1,
  size = 10,
  busy = false
const selected = new Set()
const fields = [
  ['statusFilter', '全部状态', { processed: '已处理', uploaded: '待处理', failed: '解析失败' }],
  ['formatFilter', '全部格式', { PLY: 'PLY', PCD: 'PCD', XYZ: 'XYZ' }],
  ['stageFilter', '全部生育期', {}],
  ['sort', '最近创建', { old: '最早创建', date: '采集日期', size: '点数从多到少' }],
]
const options = (choices) =>
  Object.entries(choices)
    .map(([key, label]) => `<option value="${key}">${label}</option>`)
    .join('')
main.innerHTML =
  titleBar('任务中心', newButton) +
  `<div class="stack">
  <div class="counters" id="stats"></div>
  <section class="panel record-list">
    <div class="record-top">
      <div class="row-between"><h2>任务记录</h2>
        <div class="actions">
          ${iconButton('refresh-cw', '刷新任务', 'id="btnRefresh"')}
          <button class="btn sm" id="btnCompareSelected" disabled>${icon('git-compare-arrows', 16)}对比已选任务</button>
        </div>
      </div>
      <form class="filters">
        <label class="search">${icon('search', 17)}<input type="search" id="searchInput" aria-label="搜索任务" placeholder="搜索文件名、任务编号、品种或地块"></label>
        ${fields.map(([id, label, choices]) => `<select id="${id}" aria-label="${label}"><option value="">${label}</option>${options(choices)}</select>`).join('')}
        <button type="reset" class="text-link quiet" id="btnResetFilter">重置</button>
      </form>
      <div class="row-between footline">
        <span id="filterSummary" aria-live="polite"></span>
        <div class="actions" id="batch" hidden>
          <button id="clear" class="text-link quiet">取消选择</button>
          <button id="btnDeleteSelected" class="text-link red">${icon('trash-2', 15)}删除已选</button>
        </div>
      </div>
    </div>
    <div id="taskTableWrap"></div>
    <div id="pager" class="row-between"></div>
  </section></div>`
const table = $('#taskTableWrap'),
  pager = $('#pager'),
  compare = $('#btnCompareSelected')
const checked = () => tasks.filter((t) => selected.has(t.taskId))
function counters() {
  $('#stats').innerHTML = [
    ['folder', '全部任务', tasks.length],
    ['circle-check', '已处理', tasks.filter((t) => state(t) === 'processed').length],
    ['clock-3', '待处理', tasks.filter((t) => state(t) === 'uploaded').length],
    ['chart-scatter', '累计原始点数', tasks.reduce((n, t) => n + t.pointCount, 0)],
  ]
    .map(
      ([symbol, title, value]) =>
        `<div class="panel"><span>${icon(symbol, 23)}</span><div><small>${title}</small><strong>${fmt(value)}</strong></div></div>`,
    )
    .join('')
}
function apply(reset = true) {
  if (reset) page = 1
  const word = $('#searchInput').value.trim().toLowerCase()
  const [status, format, stage, sort] = fields.map(([id]) => $('#' + id).value)
  filtered = tasks.filter(
    (t) =>
      (!word ||
        [t.taskId, t.originalFileName, t.plot, t.variety, t.note, t.stage]
          .join(' ')
          .toLowerCase()
          .includes(word)) &&
      (!status || state(t) === status) &&
      (!format || format === t.fileFormat) &&
      (!stage || stage === t.stage),
  )
  if (sort === 'old') filtered.reverse()
  if (sort === 'date') filtered.sort((a, b) => b.collectDate.localeCompare(a.collectDate))
  if (sort === 'size') filtered.sort((a, b) => b.pointCount - a.pointCount)
  page = Math.min(page, Math.max(1, Math.ceil(filtered.length / size)))
  render()
}
function updateSelection() {
  const count = selected.size,
    rows = $$('.compare-check')
  rows.forEach((input) => {
    input.checked = selected.has(input.value)
    input.closest('.task-row').classList.toggle('chosen', input.checked)
  })
  const n = rows.filter((b) => b.checked).length
  if ($('#checkAllVisible')) {
    $('#checkAllVisible').checked = n === rows.length
    $('#checkAllVisible').indeterminate = n > 0 && n < rows.length
  }
  $('#filterSummary').textContent =
    `共 ${filtered.length} 个任务　·　${count ? '已选 ' + count + ' 个' : '选择 2 至 8 个样本对比'}`
  $('#batch').hidden = !count
  compare.disabled = count < 2 || count > 8 || checked().some((t) => state(t) === 'failed')
  if (count > 8) $('#filterSummary').textContent += '（对比最多 8 个）'
  if (checked().some((t) => state(t) === 'failed'))
    $('#filterSummary').textContent += '（解析失败的任务无法对比）'
}
function render() {
  const rows = filtered.slice((page - 1) * size, page * size)
  table.innerHTML = rows.length
    ? `<div class="task-row head">
    <label><input type="checkbox" id="checkAllVisible" aria-label="选择当前页"></label>
    <span>文件 / 任务编号</span><span>样本标签</span><span>点数 / 格式</span><span>处理状态</span><span>更新时间</span><span>操作</span>
  </div>${rows
    .map(
      (t, i) => `<div class="task-row">
      <label><input type="checkbox" class="compare-check" value="${esc(t.taskId)}" aria-label="选择 ${esc(fileTitle(t))}"></label>
      <button class="info-open" data-index="${i}"><b>${esc(fileTitle(t))}</b><small>${esc(t.taskId)}</small></button>
      <div><span>${esc([t.variety, t.plot].filter(Boolean).join(' / ') || '—')}</span><small>${esc(t.stage)} · ${esc(t.collectDate)}</small></div>
      <div>${fmt(t.processedSummary?.pointCount ?? t.pointCount)}<small>${esc(t.fileFormat)}</small></div>
      <div>${badge(t)}</div>
      <div>${esc(t.updatedAt.slice(0, 10))}<small>${esc(t.updatedAt.slice(11))}</small></div>
      <div class="actions">
        ${
          state(t) === 'failed'
            ? `<button class="text-link" data-index="${i}">查看原因</button>`
            : `<a class="text-link" href="${taskLink(t.processedSummary ? 'result' : 'config', t.taskId)}">${t.processedSummary ? '查看结果' : '开始处理'}</a>`
        }
        ${iconButton('ellipsis', '任务详情与操作', `data-index="${i}"`)}
      </div>
    </div>`,
    )
    .join('')}`
    : tasks.length
      ? empty('search', '未找到匹配的任务', '', '<button id="clearFilters" class="btn">清除筛选</button>')
      : empty(
          'folder-open',
          '暂无历史任务',
          '上传文件或选择模拟样本，即可开始分析。',
          `<a class="btn" href="upload.html?sample=A">试用示例</a>${newButton}`,
        )
  if ($('#clearFilters')) $('#clearFilters').onclick = () => $('.filters').reset()
  $$('[data-index]', table).forEach((b) => (b.onclick = () => inspect(rows[b.dataset.index])))
  pager.hidden = filtered.length <= size
  if (!pager.hidden) {
    pager.innerHTML = `<span>每页 ${size} 条</span><div class="actions">
      ${iconButton('chevron-left', '上一页', 'id="prev"')}${page} / ${Math.ceil(filtered.length / size)}
      ${iconButton('chevron-right', '下一页', 'id="next"')}</div>`
    $('#prev').disabled = page === 1
    $('#next').disabled = page * size >= filtered.length
    for (const dir of ['prev', 'next'])
      $('#' + dir).onclick = () => {
        page += dir === 'next' ? 1 : -1
        render()
        $('.record-list').scrollIntoView({ block: 'start' })
      }
  }
  updateSelection()
}
function inspect(t) {
  const m = t.processedSummary?.metrics || t.metrics
  const modal = dialog(
    `<div class="pad">
    <div class="row-between"><h3 class="wrap">${esc(fileTitle(t))}</h3>${badge(t)}</div>
    ${state(t) === 'failed' ? `<div class="error">${esc(t.parseMessage)}</div>` : ''}
    ${descriptionList([
      ['任务编号', t.taskId],
      ['品种 / 地块', t.variety + ' / ' + t.plot],
      ['生育期 / 日期', t.stage + ' / ' + t.collectDate],
      ['原始 / 当前点数', fmt(t.pointCount) + ' / ' + fmt(t.processedSummary?.pointCount ?? t.pointCount)],
      ['株高 / 冠层宽度', m ? fmt(m.height) + ' / ' + fmt(m.width) + ' ' + m.lengthUnit : '—'],
      ['创建时间', t.createdAt],
      ['备注', t.note || '—'],
    ])}
    </div><div class="dialog-actions">
      <button class="text-link red" id="remove">${icon('trash-2', 16)}删除</button>
      ${
        state(t) !== 'failed'
          ? [
              ['config', '配置'],
              ['export', '导出'],
              ['result', '结果分析'],
            ]
              .map(
                ([target, label]) =>
                  `<a class="btn sm ${target === 'result' ? 'primary' : ''}" href="${taskLink(target, t.taskId)}">${label}</a>`,
              )
              .join('')
          : ''
      }
    </div>`,
    '任务详情',
  )
  $('#remove', modal).onclick = () => {
    modal.close()
    remove([t])
  }
}
async function reload(announce = false) {
  if (busy) return
  busy = true
  $('.record-list').inert = true
  table.innerHTML = '<div class="skeleton">读取任务中…</div>'
  pager.hidden = true
  try {
    tasks = (await api('/api/tasks')).tasks
    for (const id of selected) if (!tasks.some((t) => t.taskId === id)) selected.delete(id)
    const stage = $('#stageFilter'),
      current = stage.value
    stage.innerHTML =
      '<option value="">全部生育期</option>' +
      [...new Set(tasks.map((t) => t.stage).filter(Boolean))]
        .map((s) => `<option>${esc(s)}</option>`)
        .join('')
    if (tasks.some((t) => t.stage === current)) stage.value = current
    counters()
    apply(false)
    showService(true)
    if (announce) toast('任务已刷新')
  } catch (err) {
    showService(false)
    tasks = []
    selected.clear()
    filtered = []
    $('#stats').innerHTML = ''
    updateSelection()
    table.innerHTML = empty(
      'circle-alert',
      '暂时无法读取任务',
      err.message,
      '<button class="btn" id="retry">重试</button>',
    )
    $('#retry').onclick = () => reload()
  } finally {
    busy = false
    $('.record-list').inert = false
  }
}
async function remove(items) {
  if (!items.length || busy) return
  if (
    !(await confirmAction(
      '删除' + (items.length === 1 ? '任务「' + fileTitle(items[0]) + '」' : items.length + ' 个任务') + '？',
      '将永久删除所选任务、原始点云、处理结果和导出记录。此操作无法撤销。',
      '确认删除',
      true,
    ))
  )
    return
  $('.record-list').inert = true
  const deleted = new Set()
  const status = $('#filterSummary')
  for (const [index, t] of items.entries()) {
    status.textContent = `正在删除 ${index + 1} / ${items.length}…`
    try {
      await api(taskURL(t.taskId), { method: 'DELETE' })
      deleted.add(t.taskId)
    } catch {
      continue
    }
    selected.delete(t.taskId)
    try {
      localStorage.removeItem('wheat3d_options_' + t.taskId)
    } catch {}
    if (t.taskId === taskId()) clearTask()
  }
  save(
    'wheat3d_compare_ids',
    JSON.stringify(read('wheat3d_compare_ids', []).filter((id) => !deleted.has(id))),
  )
  await reload()
  toast(
    deleted.size === items.length
      ? '已删除 ' + deleted.size + ' 个任务'
      : items.length - deleted.size + ' 个任务删除失败',
    deleted.size !== items.length,
  )
}
table.onchange = (e) => {
  const current = e.target
  const affected = current.id === 'checkAllVisible' ? $$('.compare-check') : [current]
  affected.forEach((input) => (current.checked ? selected.add(input.value) : selected.delete(input.value)))
  updateSelection()
}
$('.filters').oninput = () => apply()
$('.filters').onsubmit = (e) => e.preventDefault()
$('.filters').onreset = () => setTimeout(() => apply(), 0)
$('#btnRefresh').onclick = () => reload(true)
$('#clear').onclick = () => {
  selected.clear()
  updateSelection()
}
$('#btnDeleteSelected').onclick = () => remove(checked())
compare.onclick = async () => {
  if (
    checked().some((t) => state(t) === 'uploaded') &&
    !(await confirmAction('包含待处理任务', '待处理任务将使用原始点云指标参与比较。', '继续对比'))
  )
    return
  save('wheat3d_compare_ids', JSON.stringify([...selected]))
  location.assign('compare.html?ids=' + [...selected].map(encodeURIComponent).join(','))
}
reload()
