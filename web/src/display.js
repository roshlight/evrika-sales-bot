export const statusLabels = {
  draft: 'Черновик',
  running: 'Активен',
  paused: 'На паузе',
  completed: 'Завершён',
}

export const modeLabels = {
  ai: 'ИИ-ассистент',
  human: 'Менеджер',
}

const localized = new Intl.NumberFormat('ru-RU', { maximumFractionDigits: 1 })
const localizedP = new Intl.NumberFormat('ru-RU', { maximumFractionDigits: 3 })
const dateFormatter = new Intl.DateTimeFormat('ru-RU', {
  day: 'numeric',
  month: 'short',
  year: 'numeric',
})

export function number(value) {
  return value == null ? '—' : localized.format(value)
}

export function date(value) {
  return value ? dateFormatter.format(new Date(value)) : '—'
}

export function metricValue(value, kind) {
  if (value == null) return '—'
  return kind === 'rate' ? `${number(value * 100)}%` : `${number(value)} с`
}

export function difference(value, kind, signed = true) {
  if (value == null) return '—'
  const scaled = kind === 'rate' ? value * 100 : value
  const prefix = signed && scaled > 0 ? '+' : ''
  return `${prefix}${number(scaled)} ${kind === 'rate' ? 'п. п.' : 'с'}`
}

export function pValue(value) {
  if (value == null) return '—'
  return value < 0.001 ? '< 0,001' : localizedP.format(value)
}
