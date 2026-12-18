<script setup>
import { computed, ref, watch } from 'vue'
import { ChartColumnIncreasing, FlaskConical, RefreshCw, TicketCheck } from '@lucide/vue'
import { difference, metricValue, number, pValue } from './display.js'

const props = defineProps({
  experiment: { type: Object, required: true },
  metrics: { type: Array, required: true },
  results: { type: Object, default: null },
  data: { type: String, required: true },
  loading: Boolean,
  busy: Boolean,
  readOnly: Boolean,
})
const emit = defineEmits(['data', 'refresh', 'simulate', 'operator-event'])
const count = ref(120)
const subject = ref('')
const orderKey = ref('')
const operatorEvent = ref('')

const chosen = computed(() => props.experiment.metrics.map((id) => props.metrics.find((metric) => metric.id === id)).filter(Boolean))
const primary = computed(() => chosen.value.find((metric) => metric.id === props.experiment.primary_metric))
const groups = computed(() => props.experiment.variants.map((variant) => {
  const result = props.results?.variants.find((row) => row.id === variant.id)
  return { ...variant, participants: result?.participants ?? 0, metrics: result?.metrics ?? {} }
}))
const people = computed(() => groups.value.reduce((sum, group) => sum + group.participants, 0))
const primaryScale = computed(() => {
  if (!primary.value || primary.value.kind === 'rate') return 1
  return Math.max(1, ...groups.value.map((group) => group.metrics[primary.value.id]?.value ?? 0))
})
const intervalAvailable = computed(() => chosen.value.some((metric) => (
  props.results?.comparison?.[metric.id]?.confidence_low != null
)))
const operatorEvents = computed(() => [
  { id: 'conversion', metric: 'conversion_rate', name: 'Подтверждённая продажа' },
  { id: 'lead', metric: 'lead_rate', name: 'Квалифицированный лид' },
].filter(({ metric }) => props.experiment.metrics.includes(metric)))

watch(operatorEvents, (events) => {
  if (!events.some(({ id }) => id === operatorEvent.value)) operatorEvent.value = events[0]?.id || ''
}, { immediate: true })

watch(() => props.experiment.id, () => {
  count.value = 120
  subject.value = ''
  orderKey.value = ''
})

function metricContext(value, kind) {
  if (!value || value.denominator == null) return ''
  if (kind === 'rate') return `${number(value.numerator)} из ${number(value.denominator)}`
  return `${number(value.denominator)} ответов`
}

function barWidth(group) {
  const value = group.metrics[primary.value.id]?.value ?? 0
  return `${Math.min(100, 100 * value / primaryScale.value)}%`
}
</script>

<template>
  <section class="results-section" aria-labelledby="results-title">
    <div class="section-header results-header">
      <div>
        <h2 id="results-title">Результаты</h2>
        <p>Показатели по группам A и B.</p>
      </div>
      <div class="result-actions">
        <div class="segmented" aria-label="Источник данных">
          <button type="button" :aria-pressed="data === 'live'" @click="emit('data', 'live')">Реальные</button>
          <button type="button" :aria-pressed="data === 'demo'" @click="emit('data', 'demo')">Демо</button>
        </div>
        <button type="button" class="icon-button bordered" aria-label="Обновить результаты" :disabled="loading" @click="emit('refresh')">
          <RefreshCw :size="17" :class="{ spinner: loading }" />
        </button>
      </div>
    </div>

    <div v-if="data === 'demo'" class="demo-callout">
      <div class="section-title">
        <FlaskConical :size="20" aria-hidden="true" />
        <div>
          <strong>Демонстрационные данные</strong>
          <p>Синтетические участники для проверки расчётов и интерфейса.</p>
        </div>
      </div>
      <form v-if="!readOnly" class="inline-form demo-form" @submit.prevent="emit('simulate', count)">
        <input v-model.number="count" aria-label="Количество демонстрационных участников" type="number" min="1" max="2000" step="1" required>
        <button class="button button-outline" :disabled="busy" type="submit">Сгенерировать</button>
      </form>
    </div>

    <div v-if="loading && !results" class="panel empty-state" aria-live="polite">
      <RefreshCw class="spinner" :size="24" aria-hidden="true" />
      <h3>Загружаем результаты</h3>
    </div>
    <div v-else-if="!results" class="panel empty-state">
      <div class="empty-icon"><ChartColumnIncreasing :size="24" aria-hidden="true" /></div>
      <h3>Результаты недоступны</h3>
      <p>Обновите данные, чтобы повторить запрос.</p>
    </div>
    <div v-else-if="!people" class="panel empty-state">
      <div class="empty-icon"><ChartColumnIncreasing :size="24" aria-hidden="true" /></div>
      <h3>Пока нет участников</h3>
      <p v-if="data === 'demo'">{{ readOnly ? 'Для этого теста пока не сформирована демо-выборка.' : 'Сгенерируйте выборку, чтобы увидеть расчёт.' }}</p>
      <p v-else>Показатели появятся, когда бот распределит пользователей по группам.</p>
    </div>

    <template v-else>
      <div class="results-summary">
        <article class="panel stat-card">
          <div class="stat-label">Участники</div>
          <div class="stat-value">{{ number(people) }}</div>
          <p><span v-for="group in groups" :key="group.id" class="stat-segment"><span class="legend-square" :class="'series-' + group.id" /> {{ group.id.toUpperCase() }} · {{ number(group.participants) }}</span></p>
        </article>
        <article v-for="group in groups" :key="group.id" class="panel stat-card">
          <div class="stat-label"><span class="legend-square" :class="'series-' + group.id" /> {{ group.name }}</div>
          <div class="stat-value">{{ metricValue(group.metrics[primary?.id]?.value, primary?.kind) }}</div>
          <p>{{ primary?.label }}</p>
        </article>
      </div>

      <article v-if="primary" class="panel chart-panel">
        <div class="section-header">
          <div>
            <h3>{{ primary.label }}</h3>
            <p>Основная метрика</p>
          </div>
          <span v-if="results.comparison?.[primary.id]?.delta != null" class="delta-pill">
            {{ difference(results.comparison[primary.id].delta, primary.kind) }} B − A
          </span>
        </div>
        <div class="primary-bars">
          <div v-for="group in groups" :key="group.id" class="chart-row">
            <span class="chart-name"><span class="legend-square" :class="'series-' + group.id" /> {{ group.name }}</span>
            <div class="chart-track" aria-hidden="true"><div class="chart-bar" :class="'series-' + group.id" :style="{ width: barWidth(group) }" /></div>
            <strong>{{ metricValue(group.metrics[primary.id]?.value, primary.kind) }}</strong>
          </div>
        </div>
      </article>

      <article class="panel table-panel">
        <div class="panel-heading">
          <h3>Сравнение метрик</h3>
          <p>Разница рассчитана как B минус A.</p>
        </div>
        <div class="table-scroll">
          <table>
            <thead>
              <tr>
                <th scope="col">Метрика</th>
                <th v-for="group in groups" :key="group.id" scope="col">{{ group.id.toUpperCase() }} · {{ group.name }}</th>
                <th scope="col">Разница</th>
                <th scope="col">95% ДИ</th>
                <th scope="col">p-значение</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="metric in chosen" :key="metric.id">
                <th scope="row">
                  {{ metric.label }}
                  <small v-if="metric.id === experiment.primary_metric">Основная</small>
                </th>
                <td v-for="group in groups" :key="group.id">
                  <strong>{{ metricValue(group.metrics[metric.id]?.value, metric.kind) }}</strong>
                  <small>{{ metricContext(group.metrics[metric.id], metric.kind) }}</small>
                </td>
                <td>{{ difference(results.comparison?.[metric.id]?.delta, metric.kind) }}</td>
                <td class="interval-cell">
                  <template v-if="results.comparison?.[metric.id]?.confidence_low != null">
                    {{ difference(results.comparison[metric.id].confidence_low, metric.kind, false) }}
                    … {{ difference(results.comparison[metric.id].confidence_high, metric.kind, false) }}
                  </template>
                  <template v-else>—</template>
                </td>
                <td>{{ pValue(results.comparison?.[metric.id]?.p_value) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <p class="table-note">
          Время считается по первым ответам среди получивших ответ. Сравнивайте его вместе с долей ответов.
          <template v-if="intervalAvailable"> 95% ДИ — доверительный интервал для разницы долей.</template>
        </p>
      </article>
    </template>

    <details v-if="!readOnly && data === 'live' && operatorEvents.length && experiment.started_at" class="panel conversion-panel">
      <summary><TicketCheck :size="18" aria-hidden="true" /> {{ operatorEvents.length > 1 ? 'Записать результат продажи' : operatorEvent === 'conversion' ? 'Записать подтверждённую продажу' : 'Записать квалифицированный лид' }}</summary>
      <form class="conversion-form" @submit.prevent="emit('operator-event', operatorEvent, { subject: 'telegram:' + subject.trim(), key: orderKey.trim() })">
        <p>Событие засчитывается участнику выбранного эксперимента.</p>
        <label v-if="operatorEvents.length > 1">
          <span class="field-label">Событие</span>
          <select v-model="operatorEvent" class="operator-event-select">
            <option v-for="event in operatorEvents" :key="event.id" :value="event.id">{{ event.name }}</option>
          </select>
        </label>
        <div class="conversion-grid">
          <label><span class="field-label">Telegram ID участника</span><input v-model.trim="subject" required inputmode="numeric" pattern="[1-9][0-9]{0,18}" placeholder="123456789"></label>
          <label><span class="field-label">{{ operatorEvent === 'conversion' ? 'Номер заказа' : 'Номер заявки' }}</span><input v-model.trim="orderKey" required maxlength="200" placeholder="Например, 8421"></label>
          <button class="button button-primary" type="submit" :disabled="busy">Записать</button>
        </div>
      </form>
    </details>
  </section>
</template>
