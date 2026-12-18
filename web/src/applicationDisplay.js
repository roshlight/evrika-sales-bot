export const applicationStatuses = {
  new: 'Новая',
  in_progress: 'В работе',
  waiting_customer: 'Ждёт клиента',
  resolved: 'Решена',
  closed: 'Закрыта',
}

export const applicationTransitions = {
  new: ['in_progress', 'waiting_customer', 'resolved', 'closed'],
  in_progress: ['waiting_customer', 'resolved', 'closed'],
  waiting_customer: ['in_progress', 'resolved', 'closed'],
  resolved: ['closed'],
  closed: [],
}

export const applicationSources = {
  consultation: 'Консультация',
  sales_experiment: 'Эксперимент продаж',
}

const dateTimeFormatter = new Intl.DateTimeFormat('ru-RU', {
  day: 'numeric',
  month: 'short',
  hour: '2-digit',
  minute: '2-digit',
})

export function dateTime(value) {
  return value ? dateTimeFormatter.format(new Date(value)) : '—'
}
