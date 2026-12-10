// CSV export that is safe to open in Excel or Google Sheets.

// Text starting with one of these is run as a formula by spreadsheet apps
// (CSV / formula injection). Such text is prefixed with a quote mark.
const FORMULA_PREFIX = /^[=+\-@\t\r]/

export const csvCell = (value: unknown) => {
  let text = value === null || value === undefined ? '' : String(value)

  if (typeof value === 'string' && FORMULA_PREFIX.test(text)) {
    text = `'${text}`
  }

  return `"${text.replace(/"/g, '""')}"`
}

export const downloadCsv = (filename: string, rows: unknown[][]) => {
  const content =
    '\uFEFF' + rows.map((row) => row.map(csvCell).join(',')).join('\r\n')

  const url = URL.createObjectURL(
    new Blob([content], { type: 'text/csv;charset=utf-8;' }),
  )
  const link = document.createElement('a')

  link.href = url
  link.download = filename

  document.body.appendChild(link)
  link.click()
  document.body.removeChild(link)
  URL.revokeObjectURL(url)
}
