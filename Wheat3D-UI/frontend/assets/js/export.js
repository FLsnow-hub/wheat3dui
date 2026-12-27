import {
  $,
  $$,
  main,
  icon,
  iconButton,
  titleBar,
  request,
  esc,
  fmt,
  fileTitle,
  taskLink,
  taskURL,
  currentTask,
  flow,
  loading,
  toast,
  download,
  descriptionList,
  badge,
  state,
} from './common.js'

const task = await currentTask('报告导出')
if (task) display(task)

function display(t) {
  const id = t.taskId,
    url = taskURL(id),
    safeName = (name) => name.replace(/[/\\:*?"<>|\x00-\x1f]/g, '_')
  const choices = [
    [
      'csv',
      'file-spreadsheet',
      '表型指标报告',
      '样本标签、处理配置、点数、质量与几何指标',
      id + '_result.csv',
      '/api/export/' + encodeURIComponent(id),
      state(t) !== 'failed',
    ],
    ['raw', 'file-box', '原始点云', fileTitle(t), safeName(fileTitle(t)), url + '/raw-file', true],
    [
      'processed',
      'layers',
      '预处理点云',
      t.processedPath ? 'Open3D 处理后的点云文件' : '处理完成后可下载',
      id + '_processed.ply',
      url + '/processed-file',
      !!t.processedPath,
    ],
  ]
  if (t.completionPath && t.completedAt >= t.processedAt)
    choices.push([
      'completed',
      'scan-box',
      '补全点云',
      'WheatPC-SSL 推理后的点云文件',
      id + '_completed.ply',
      url + '/completed-file',
      true,
    ])
  const current = t.processedSummary || t,
    m = current.metrics
  main.innerHTML =
    titleBar('报告导出', flow(id, !!t.processedSummary)) +
    `
  <div class="work-grid"><div class="stack">
    <section class="panel pad">
      <div class="row-between"><h2>选择导出内容</h2><button class="text-link" id="all">全选</button></div>
      <div class="exports">${choices
        .map(
          ([key, symbol, name, desc, file, , enabled], i) => `
        <div class="output ${enabled ? '' : 'unavailable'}">
          <label><input type="checkbox" id="o_${key}" ${enabled ? '' : 'disabled'} ${i === (state(t) === 'failed' ? 1 : 0) ? 'checked' : ''}>
          <span class="out-icon">${icon(symbol, 23)}</span>
          <span><b>${name}</b> <em>${esc(file.split('.').at(-1).toUpperCase())}</em><small>${esc(desc)}</small></span></label>
          ${enabled ? iconButton('download', '下载' + name, `data-file="${i}"`) : ''}
        </div>`,
        )
        .join('')}</div>
      <div class="below"><small id="count" aria-live="polite"></small>
        <button class="btn primary" id="btnGenerate">${icon('download')}下载所选</button></div>
      <div class="error" id="genMsg" role="alert"></div>
    </section>
    ${
      m
        ? `<section class="panel pad"><div class="row-between"><h2>指标预览</h2><a class="text-link" href="${taskLink('result', id)}">查看结果 ${icon('arrow-right', 16)}</a></div>
      <div class="metrics">${[
        ['原始点数', t.pointCount, ''],
        ['当前点数', current.pointCount, ''],
        ['株高', m.height, m.lengthUnit],
        ['冠层宽度', m.width, m.lengthUnit],
      ]
        .map(
          ([key, val, unit]) =>
            `<div class="metric"><span>${key}</span><strong>${fmt(val)} <small>${esc(unit)}</small></strong></div>`,
        )
        .join('')}</div>
      </section>`
        : ''
    }
    </div>
    <aside class="panel pad summary">
      <div class="row-between"><h2>导出任务</h2><a class="text-link" href="task.html">切换任务 ${icon('chevron-right', 16)}</a></div>
      <div class="file-line">${icon('file-box')}<b>${esc(fileTitle(t))}</b>${badge(t)}</div>
      ${descriptionList([
        ['任务编号', t.taskId],
        ['品种', t.variety],
        ['地块', t.plot],
        ['生育期', t.stage],
        ['采集日期', t.collectDate],
        ['坐标单位 / 高度轴', t.coordinateUnit + ' / ' + t.verticalAxis],
        ['创建时间', t.createdAt],
        ['处理时间', t.processedAt],
      ])}
      ${!t.processedPath && m ? `<a class="btn wide" href="${taskLink('config', id)}">去处理点云</a>` : ''}
    </aside></div>`

  const inputs = $$('.output input:enabled'),
    generate = $('#btnGenerate'),
    all = $('#all')
  function update() {
    const n = inputs.filter((b) => b.checked).length
    all.textContent = n === inputs.length ? '取消全选' : '全选'
    generate.disabled = !n
    $('#count').textContent = `已选 ${n} 项${n > 1 ? ' · 合并为 ZIP 文件' : ''}`
    generate.innerHTML = icon(n > 1 ? 'file-archive' : 'download') + (n > 1 ? '打包下载' : '下载所选')
  }
  async function get(items, button) {
    const done = loading(button, items.length > 1 ? '正在打包…' : '')
    $('.exports').inert = true
    all.disabled = true
    generate.disabled = true
    $('#genMsg').textContent = ''
    try {
      if (items.length === 1) {
        const res = await request(items[0][5])
        download(await res.blob(), items[0][4])
      } else {
        const { zipSync } = await import('../vendor/fflate.js')
        const files = Object.create(null)
        for (const [key, , , , file, path] of items) {
          const response = await request(path)
          files[key + '/' + file] = new Uint8Array(await response.arrayBuffer())
        }
        download(new Blob([zipSync(files, { level: 0 })], { type: 'application/zip' }), id + '.zip')
      }
      toast('文件已生成，正在下载')
    } catch (err) {
      $('#genMsg').textContent = '下载失败，请重试或分开下载。' + err.message
    } finally {
      done()
      $('.exports').inert = false
      all.disabled = false
      update()
    }
  }
  all.onclick = () => {
    const checked = !inputs.every((b) => b.checked)
    inputs.forEach((b) => (b.checked = checked))
    update()
  }
  inputs.forEach((b) => (b.onchange = update))
  $$('[data-file]').forEach((b) => (b.onclick = () => get([choices[b.dataset.file]], b)))
  generate.onclick = () =>
    get(
      choices.filter(([key]) => $('#o_' + key).checked),
      generate,
    )
  update()
}
