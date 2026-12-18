<script setup>
import { onMounted, ref } from 'vue'
import { Activity, CircleAlert, Database, FlaskConical, Inbox, Radio, RefreshCw, Server } from '@lucide/vue'
import { applicationStatuses, dateTime } from './applicationDisplay.js'
import { number } from './display.js'

const props = defineProps({ request: { type: Function, required: true } })
const summary = ref(null)
const loading = ref(true)
const error = ref('')
const telegramLabels = {
  online: 'В сети',
  error: 'Ошибка',
  stale: 'Давно без сигнала',
  unknown: 'Нет сигнала',
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    summary.value = await props.request('/developer/diagnostics')
  } catch (cause) {
    if (cause.name !== 'AbortError') {
      summary.value = null
      error.value = cause.message
    }
  } finally {
    loading.value = false
  }
}

onMounted(load)
</script>

<template>
  <header class="page-header">
    <div><h1>Разработчик</h1><p>Состояние сервисов и общие счётчики.</p></div>
    <button type="button" class="button button-outline" :disabled="loading" @click="load">
      <RefreshCw :size="17" :class="{ spinner: loading }" aria-hidden="true" /> Обновить
    </button>
  </header>

  <div v-if="error" class="banner banner-error" role="alert">
    <CircleAlert :size="18" aria-hidden="true" /><span>{{ error }}</span>
    <button type="button" class="small-button" @click="load">Повторить запрос</button>
  </div>
  <div v-if="!summary && loading" class="panel empty-state" role="status"><Activity :size="24" aria-hidden="true" /><h3>Проверяем сервисы…</h3></div>

  <template v-if="summary">
    <div class="diagnostic-grid">
      <article class="panel diagnostic-card">
        <div class="template-icon accent-blue"><Server :size="22" aria-hidden="true" /></div>
        <h2>Python API</h2>
        <span class="status-pill status-running">Отвечает</span>
      </article>
      <article class="panel diagnostic-card">
        <div class="template-icon accent-violet"><Database :size="22" aria-hidden="true" /></div>
        <h2>Хранилище</h2>
        <span class="status-pill" :class="summary.storage === 'ok' ? 'status-running' : 'status-paused'">{{ summary.storage === 'ok' ? 'Доступно' : 'Недоступно' }}</span>
      </article>
      <article class="panel diagnostic-card">
        <div class="template-icon accent-green"><Radio :size="22" aria-hidden="true" /></div>
        <h2>Telegram-бот</h2>
        <span class="status-pill" :class="summary.telegram_status.state === 'online' ? 'status-running' : ['error', 'stale'].includes(summary.telegram_status.state) ? 'status-paused' : 'status-draft'">
          {{ telegramLabels[summary.telegram_status.state] || telegramLabels.unknown }}
        </span>
        <p>Последний сигнал · {{ dateTime(summary.telegram_status.checked_at) }}</p>
      </article>
    </div>

    <div class="diagnostic-aggregates">
      <article class="panel diagnostic-aggregate">
        <div class="section-title">
          <div class="template-icon accent-blue"><Inbox :size="22" aria-hidden="true" /></div>
          <div><h2>Заявки</h2><p>{{ number(summary.applications.total) }} всего</p></div>
        </div>
        <dl class="diagnostic-counts">
          <div v-for="(label, status) in applicationStatuses" :key="status"><dt>{{ label }}</dt><dd>{{ number(summary.applications.counts[status] ?? 0) }}</dd></div>
        </dl>
      </article>
      <article class="panel diagnostic-aggregate">
        <div class="section-title">
          <div class="template-icon accent-violet"><FlaskConical :size="22" aria-hidden="true" /></div>
          <div><h2>Эксперименты</h2><p>{{ number(summary.experiments.total) }} всего</p></div>
        </div>
        <dl class="diagnostic-counts">
          <div><dt>Активные эксперименты</dt><dd>{{ number(summary.experiments.running) }}</dd></div>
        </dl>
      </article>
    </div>
  </template>
</template>
