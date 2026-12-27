import {
  $,
  $$,
  main,
  icon,
  iconButton,
  titleBar,
  request,
  api,
  post,
  esc,
  fmt,
  fileTitle,
  taskLink,
  params,
  dialog,
  empty,
  newButton,
  loading,
  toast,
  read,
  save,
  state,
  badge,
  download,
} from './common.js'

const stored = read('wheat3d_compare_ids', [])
const fromLink = params.has('ids') ? params.get('ids').split(',') : Array.isArray(stored) ? stored : []
let ids = [...new Set([params.get('add'), ...fromLink].filter(Boolean))].slice(0, 8)
const colors = ['#269465', '#538ada', '#cc8b28', '#9473cf', '#da6d65', '#1f9da4', '#c66899', '#728339']
const metrics = [
  ['height', '株高', 'lengthUnit'],
  ['width', '冠层宽度', 'lengthUnit'],
  ['recommendedVolume', '推荐体积', 'volumeUnit'],
  ['density', '点云体积密度', 'densityUnit'],
  ['convexHullVolume', '凸包体积', 'volumeUnit'],
  ['occupiedVoxelVolume', '体素占据体积', 'volumeUnit'],
  ['meanPointSpacing', '平均点间距', 'spacingUnit'],
]
main.innerHTML =
  titleBar(
    '多样本对比',
    `${iconButton('refresh-cw', '刷新对比', 'id="btnRefresh"')}
  <button class="btn" id="pick">${icon('plus')}选择样本</button>
  <button class="btn primary" id="btnExportCompare" disabled>${icon('download', 16)}导出 CSV</button>`,
  ) + '<div class="stack" id="comparison"></div>'
const content = $('#comparison'),
  exporter = $('#btnExportCompare')
function picker(all, root) {
  const chosen = new Set(ids.filter((id) => all.some((t) => t.taskId === id)))
  const list = $('.pick-list', root),
    run = $('.compare-run', root),
    search = $('input[type=search]', root)
  function update() {
    run.textContent = '开始对比 (' + chosen.size + '/8)'
    run.disabled = chosen.size < 2
    $$('input[type=checkbox]', list).forEach((b) => {
      b.checked = chosen.has(b.value)
      b.disabled = !b.checked && chosen.size >= 8
    })
  }
  function filter() {
    const word = search.value.trim().toLowerCase()
    list.innerHTML =
      all
        .filter((t) =>
          [t.originalFileName, t.taskId, t.stage, t.variety, t.plot, t.collectDate]
            .join(' ')
            .toLowerCase()
            .includes(word),
        )
        .map(
          (t) => `<label><input type="checkbox" value="${esc(t.taskId)}">
        <span><b>${esc(fileTitle(t))}</b><small>${esc([t.variety, t.plot, t.stage, t.collectDate].join(' · '))}</small>
        <small>${esc(t.taskId)}</small></span>${badge(t)}</label>`,
        )
        .join('') || empty('search', '未找到样本')
    update()
  }
  list.onchange = (e) => {
    const b = e.target
    b.checked ? chosen.add(b.value) : chosen.delete(b.value)
    update()
  }
  search.oninput = filter
  $('.clear', root).onclick = () => {
    chosen.clear()
    update()
  }
  run.onclick = () => {
    ids = [...chosen]
    save('wheat3d_compare_ids', JSON.stringify(ids))
    history.replaceState(null, '', 'compare.html?ids=' + ids.map(encodeURIComponent).join(','))
    if (root.tagName === 'DIALOG') root.close()
    compare()
  }
  filter()
}
async function choose(inline = false) {
  const stop = loading($('#pick'), '读取中')
  try {
    const all = (await api('/api/tasks')).tasks.filter((t) => state(t) !== 'failed')
    const body =
      all.length < 2
        ? empty(
            'git-compare-arrows',
            '至少需要两个有效任务',
            '已有 ' + all.length + ' 个可用任务，请再添加样本。',
            `<a href="upload.html?sample=${all[0]?.originalFileName?.includes('sample_A') ? 'B' : 'A'}" class="btn">使用示例</a>${newButton}`,
          )
        : `<div class="pick-controls"><label class="search">${icon('search', 17)}<input type="search" aria-label="搜索可对比任务" placeholder="搜索样本或地块"></label>
      <div class="row-between"><small>选择 2 至 8 个样本，待处理任务按原始指标比较。</small><button class="text-link quiet clear">清空</button></div></div>
      <div class="pick-list"></div><div class="dialog-actions"><a class="btn" href="upload.html">添加样本</a><button class="btn primary compare-run"></button></div>`
    if (inline) {
      content.innerHTML = `<div class="panel picker">${body}</div>`
      $('#pick').hidden = true
      exporter.hidden = true
    }
    const root = inline ? content : dialog(body, '选择对比样本', 'picker')
    if (all.length >= 2) picker(all, root)
  } catch (err) {
    toast(err.message, true)
  } finally {
    stop()
  }
}
function render({ items, summary, trend, warnings }) {
  const metric = (t, [key, , unit]) =>
    fmt(t.metrics[key], key === 'meanPointSpacing' ? 5 : 3) + ' ' + esc(t.metrics[unit] || '')
  const name = (
    t,
    i,
  ) => `<a href="${taskLink('result', t.taskId)}" class="color-name" style="--tag:${colors[i]}">
    <b>${esc(t.variety || fileTitle(t))}</b><small>${esc(t.collectDate)} · ${esc(t.stage)}</small></a>`
  const table = (
    header,
    row,
  ) => `<div class="scroll-table" tabindex="0"><table><thead><tr>${header.map((h) => `<th>${h}</th>`).join('')}</tr></thead>
    <tbody>${items
      .map(
        (t, i) =>
          `<tr>${row(t, i)
            .map((v, col) => `<td data-label="${header[col]}">${v}</td>`)
            .join('')}</tr>`,
      )
      .join('')}</tbody></table></div>`
  const fullTable = table(['样本', ...metrics.map((m) => m[1])], (t, i) => [
    name(t, i),
    ...metrics.map(
      (m) =>
        metric(t, m) +
        (m[0] === 'recommendedVolume' ? `<small>${esc(t.metrics.recommendedVolumeMethod)}</small>` : ''),
    ),
  ])
  const overview = table(
    [
      '任务 / 原始文件',
      '地块 / 生育期',
      '单位 / 高度轴',
      '分析依据',
      '原始 → 当前点数',
      '减少率',
      '质量 / 耗时',
    ],
    (t, i) => [
      `<a href="${taskLink('result', t.taskId)}">${esc(t.taskId)}</a><small>${esc(fileTitle(t))}</small>`,
      esc(t.plot) + ' / ' + esc(t.stage),
      esc(t.coordinateUnit) + ' / ' + esc(t.verticalAxis),
      t.analysisBasis === 'processed' ? '预处理' : '原始点云',
      fmt(t.originalPointCount) + ' → ' + fmt(t.currentPointCount),
      fmt(t.reductionRate) + '%',
      esc(t.qualityLevel) + '<small>' + fmt(t.processingTimeSeconds, 4) + ' s</small>',
    ],
  )
  function chart(m) {
    const maximum = Math.max(...items.map((t) => +t.metrics[m[0]] || 0))
    const units = new Set(items.map((t) => t.metrics[m[2]]))
    return `<section class="chart"><h3>${m[1]}</h3>${items
      .map(
        (t, i) => `
      <button data-index="${i}" style="--tag:${colors[i]}" title="${esc(fileTitle(t))} · ${esc(t.collectDate)}">
        <span>${esc(t.variety || '样本 ' + (i + 1))} · ${esc(t.stage)}<b>${metric(t, m)}</b></span>
        ${units.size === 1 ? `<i><i style="width:${maximum ? (100 * t.metrics[m[0]]) / maximum : 0}%"></i></i>` : ''}
      </button>`,
      )
      .join('')}</section>`
  }
  const longitudinal = summary.comparisonMode === 'longitudinal'
  content.innerHTML = `<section class="panel pad">
      <div class="row-between"><h2>${longitudinal ? '时间序列长势分析' : '横向样本比较'}</h2>
        <small>${esc(summary.stageSpan)}　·　已处理 ${summary.processedCount} / ${items.length}</small></div>
      <div class="legend">${items.map((t, i) => `<button data-index="${i}" aria-pressed="false" style="--tag:${colors[i]}">${esc(t.variety || '样本 ' + (i + 1))} · ${esc(t.collectDate)}</button>`).join('')}</div>
      <div class="detail-grid charts">${metrics.slice(0, 4).map(chart).join('')}</div>
      ${warnings.length ? `<div class="notice">${icon('info', 16)}<div>${warnings.map(esc).join('<br>')}</div></div>` : ''}
    </section>
    <section class="panel table-panel"><h2>表型指标</h2>${fullTable}</section>
    <section class="panel table-panel"><h2>对比任务</h2>${overview}</section>
    <section class="panel pad insights"><h2>${longitudinal ? '长势变化' : '样本差异'}</h2>
       ${(summary.physicalComparable ? trend.statements : ['单位或高度方向不一致时，请核对采集设置后再解释差值。']).map((s) => `<p>${esc(s)}</p>`).join('')}</section>`
  let active
  $$('[data-index]', content).forEach(
    (b) =>
      (b.onclick = () => {
        active = active === b.dataset.index ? null : b.dataset.index
        $$('[data-index]', content).forEach((row) => {
          row.classList.toggle('dim', active != null && row.dataset.index !== active)
          row.setAttribute('aria-pressed', row.dataset.index === active)
        })
      }),
  )
}
async function compare() {
  $('#pick').hidden = false
  exporter.hidden = false
  exporter.disabled = true
  $('#btnRefresh').disabled = true
  content.innerHTML = '<div class="skeleton">正在读取样本…</div>'
  if (ids.length < 2) {
    content.innerHTML = `<section class="panel">${empty('git-compare-arrows', '选择数据开始对比', '请选择 2 至 8 个样本。', newButton)}</section>`
    await choose(true)
  } else {
    $('#pick').disabled = true
    try {
      render(await api('/api/compare', post({ taskIds: ids })))
      exporter.disabled = false
    } catch (e) {
      content.innerHTML = `<section class="panel">${empty('circle-alert', '暂时无法对比', e.message, '<button class="btn" id="again">重新选择</button>')}</section>`
      $('#again').onclick = () => choose()
    } finally {
      $('#pick').disabled = false
    }
  }
  $('#btnRefresh').disabled = false
}
$('#pick').onclick = () => choose()
$('#btnRefresh').onclick = compare
exporter.onclick = async () => {
  const done = loading(exporter, '生成中…')
  try {
    const res = await request('/api/compare/export', post({ taskIds: ids }))
    download(await res.blob(), 'Wheat3D-compare-' + new Date().toISOString().slice(0, 10) + '.csv')
    toast('对比报告已生成')
  } catch (err) {
    toast(err.message, true)
  } finally {
    done()
  }
}
compare()
