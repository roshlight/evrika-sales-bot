<script setup>
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { CircleAlert, ClipboardList, Clock3, Eye, LockKeyhole, RefreshCw, Search, X } from '@lucide/vue'
import { applicationSources, applicationStatuses, applicationTransitions, dateTime } from './applicationDisplay.js'
import { number } from './display.js'

const props = defineProps({ request: { type: Function, required: true } })

const statusFilter = ref('')
const query = ref('')
const items = ref([])
const counts = ref({})
const listLoading = ref(true)
const listError = ref('')
const selectedNumber = ref(null)
const detail = ref(null)
const detailPanel = ref(null)
const detailLoading = ref(false)
const detailError = ref('')
const saved = ref('')
const editingStatus = ref('')
const customerMessage = ref('')
const internalNote = ref('')
const saving = ref(false)
const conflict = ref(false)
let listRequest = 0
let detailRequest = 0
let searchTimer = null

const total = computed(() => Object.values(counts.value).reduce((sum, count) => sum + count, 0))
const statusOptions = computed(() => detail.value ? [detail.value.status, ...(applicationTransitions[detail.value.status] || [])] : [])
const changed = computed(() => detail.value && (
  editingStatus.value !== detail.value.status
  || customerMessage.value.trim() !== (detail.value.customer_message ?? '')
  || internalNote.value.trim()
))

async function loadList() {
  const sequence = ++listRequest
  listLoading.value = true
  listError.value = ''
  const parameters = new URLSearchParams()
  if (statusFilter.value) parameters.set('status', statusFilter.value)
  if (query.value.trim()) parameters.set('query', query.value.trim())
  try {
    const data = await props.request('/applications' + (parameters.size ? '?' + parameters : ''))
    if (sequence !== listRequest) return
    counts.value = data.counts
    items.value = data.items
  } catch (cause) {
    if (sequence === listRequest && cause.name !== 'AbortError') listError.value = cause.message
  } finally {
    if (sequence === listRequest) listLoading.value = false
  }
}

function useDetail(application, keepMessage = null, keepNote = '') {
  detail.value = application
  editingStatus.value = application.status
  customerMessage.value = keepMessage ?? application.customer_message ?? ''
  internalNote.value = keepNote
}

async function openDetail(applicationNumber, preserveDraft = false) {
  const sequence = ++detailRequest
  const previous = detail.value
  const keepDraft = preserveDraft && previous?.number === applicationNumber
  const keepMessage = keepDraft && customerMessage.value.trim() !== (previous.customer_message ?? '')
    ? customerMessage.value : null
  const keepNote = keepDraft ? internalNote.value : ''
  if (!keepDraft) conflict.value = false
  if (selectedNumber.value !== applicationNumber) detail.value = null
  selectedNumber.value = applicationNumber
  detailLoading.value = true
  detailError.value = ''
  saved.value = ''
  if (window.matchMedia('(max-width: 1170px)').matches) {
    await nextTick()
    detailPanel.value?.scrollIntoView({ block: 'start' })
  }
  try {
    const view = await props.request('/applications/' + encodeURIComponent(applicationNumber))
    if (sequence !== detailRequest) return
    useDetail(view, keepMessage, keepNote)
    if (keepDraft) saved.value = 'Версия обновлена. Проверьте изменения перед сохранением.'
    conflict.value = false
  } catch (cause) {
    if (sequence === detailRequest && cause.name !== 'AbortError') detailError.value = cause.message
  } finally {
    if (sequence === detailRequest) detailLoading.value = false
  }
}

function closeDetail() {
  detailRequest += 1
  selectedNumber.value = null
  detail.value = null
  detailLoading.value = false
  conflict.value = false
}

async function save() {
  const application = detail.value
  const sequence = detailRequest
  if (!application || saving.value || conflict.value || !changed.value) return
  const message = customerMessage.value.trim()
  const note = internalNote.value.trim()
  const body = { status: editingStatus.value, version: application.version }
  if (message !== (application.customer_message ?? '')) body.customer_message = message
  if (note) body.internal_note = note
  saving.value = true
  detailError.value = ''
  saved.value = ''
  try {
    const updated = await props.request('/applications/' + encodeURIComponent(application.number), { method: 'PATCH', body })
    if (sequence === detailRequest) {
      useDetail(updated)
      saved.value = 'Изменения сохранены.'
    }
    await loadList()
  } catch (cause) {
    if (sequence !== detailRequest || cause.name === 'AbortError') return
    conflict.value = cause.status === 409
    detailError.value = conflict.value ? 'Другой сотрудник изменил заявку. Загрузите актуальную версию, чтобы продолжить.' : cause.message
  } finally {
    saving.value = false
  }
}

watch(statusFilter, loadList)
watch(query, () => {
  clearTimeout(searchTimer)
  searchTimer = setTimeout(loadList, 250)
})
onMounted(loadList)
onUnmounted(() => {
  clearTimeout(searchTimer)
  listRequest += 1
  detailRequest += 1
})
</script>

<template>
  <header class="page-header applications-heading">
    <div><h1>Заявки</h1><p>Обращения клиентов из Telegram.</p></div>
    <button type="button" class="button button-outline" :disabled="listLoading" @click="loadList">
      <RefreshCw :size="17" :class="{ spinner: listLoading }" aria-hidden="true" /> Обновить список
    </button>
  </header>

  <div class="application-counts" aria-label="Фильтр по статусу">
    <button class="panel application-count" type="button" :aria-pressed="statusFilter === ''" @click="statusFilter = ''">
      <strong>{{ number(total) }}</strong><span>Все заявки</span>
    </button>
    <button
      v-for="(label, status) in applicationStatuses"
      :key="status"
      class="panel application-count"
      type="button"
      :aria-pressed="statusFilter === status"
      @click="statusFilter = status"
    >
      <strong>{{ number(counts[status] ?? 0) }}</strong><span>{{ label }}</span>
    </button>
  </div>

  <div v-if="listError" class="banner banner-error" role="alert">
    <CircleAlert :size="18" aria-hidden="true" /><span>{{ listError }}</span>
    <button type="button" class="small-button" @click="loadList">Повторить запрос</button>
  </div>

  <div class="applications-workspace" :class="{ 'has-detail': selectedNumber }">
    <section class="panel table-panel application-queue" aria-labelledby="application-queue-title" :aria-busy="listLoading">
      <div class="table-toolbar application-toolbar">
        <h2 id="application-queue-title">Очередь заявок</h2>
        <label class="search application-search">
          <Search :size="17" aria-hidden="true" />
          <input v-model="query" type="search" maxlength="100" aria-label="Поиск по номеру заявки или Telegram ID" placeholder="Номер заявки или Telegram ID">
        </label>
      </div>
      <div v-if="items.length" class="table-scroll">
        <table class="application-table">
          <thead><tr><th scope="col">Номер</th><th scope="col">Статус</th><th scope="col">Источник</th><th scope="col">Создана</th></tr></thead>
          <tbody>
            <tr v-for="item in items" :key="item.number" :class="{ 'application-selected': selectedNumber === item.number }">
              <th scope="row"><button type="button" class="row-title" :aria-pressed="selectedNumber === item.number" @click="openDetail(item.number)">{{ item.number }}</button></th>
              <td><span class="status-pill" :class="'app-status-' + item.status">{{ applicationStatuses[item.status] }}</span></td>
              <td>{{ applicationSources[item.source] || 'Telegram' }}</td>
              <td class="muted text-nowrap">{{ dateTime(item.created_at) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <div v-else class="empty-state" aria-live="polite">
        <div class="empty-icon"><ClipboardList :size="25" aria-hidden="true" /></div>
        <h3>{{ listLoading ? 'Загружаем заявки' : listError ? 'Очередь недоступна' : query.trim() || statusFilter ? 'Нет заявок по фильтру' : 'Пока нет заявок' }}</h3>
      </div>
    </section>

    <section v-if="selectedNumber" ref="detailPanel" class="panel application-detail" :aria-busy="detailLoading" aria-labelledby="application-detail-title">
      <header class="application-detail-header">
        <div>
          <h2 id="application-detail-title">{{ selectedNumber }}</h2>
          <p v-if="detail">{{ applicationSources[detail.source] || 'Telegram' }} · {{ dateTime(detail.created_at) }}</p>
        </div>
        <button type="button" class="icon-button" aria-label="Закрыть заявку" @click="closeDetail"><X :size="20" aria-hidden="true" /></button>
      </header>
      <p v-if="detailLoading && !detail" class="muted" role="status">Загружаем заявку…</p>
      <div v-if="detailError" class="banner banner-error app-detail-banner" role="alert">
        <CircleAlert :size="17" aria-hidden="true" /><span>{{ detailError }}</span>
        <button v-if="conflict || !detail" type="button" class="small-button" :disabled="detailLoading" @click="openDetail(selectedNumber, conflict)">Загрузить версию</button>
      </div>
      <p v-if="saved" class="banner banner-success app-detail-banner" role="status">{{ saved }}</p>
      <template v-if="detail">
        <dl class="application-meta">
          <div><dt>Telegram ID клиента</dt><dd>{{ detail.telegram_user_id }}</dd></div>
          <div><dt>Обновлена</dt><dd>{{ dateTime(detail.updated_at) }}</dd></div>
        </dl>
        <form class="application-form" @submit.prevent="save">
          <label class="field-label" for="application-status">Статус заявки</label>
          <select id="application-status" v-model="editingStatus" :disabled="saving || detailLoading">
            <option v-for="status in statusOptions" :key="status" :value="status">{{ applicationStatuses[status] }}</option>
          </select>

          <label class="field-label application-field-label" for="application-public"><Eye :size="16" aria-hidden="true" /> Сообщение клиенту</label>
          <p id="public-visibility" class="field-help">Клиент увидит этот текст при проверке статуса в Telegram.</p>
          <textarea id="application-public" v-model="customerMessage" aria-describedby="public-visibility" rows="3" maxlength="1000" :disabled="saving || detailLoading" />

          <label class="field-label application-field-label" for="application-internal"><LockKeyhole :size="16" aria-hidden="true" /> Внутренняя заметка</label>
          <p id="internal-visibility" class="field-help">Видна только сотрудникам с доступом к заявкам.</p>
          <textarea id="application-internal" v-model="internalNote" aria-describedby="internal-visibility" rows="3" maxlength="2000" :disabled="saving || detailLoading" />
          <button type="submit" class="button button-primary" :disabled="!changed || saving || detailLoading || conflict">{{ saving ? 'Сохраняем…' : 'Сохранить изменения' }}</button>
        </form>

        <div class="application-history">
          <h3><Clock3 :size="18" aria-hidden="true" /> История изменений</h3>
          <ol v-if="detail.history?.length">
            <li v-for="(event, index) in detail.history" :key="event.created_at + index">
              <div class="history-heading"><span class="status-pill" :class="'app-status-' + event.status">{{ applicationStatuses[event.status] }}</span><time :datetime="event.created_at">{{ dateTime(event.created_at) }}</time></div>
              <p v-if="event.actor" class="history-actor">{{ event.actor }}</p>
              <div v-if="event.customer_message" class="history-message"><span>Сообщение клиенту</span><p>{{ event.customer_message }}</p></div>
              <div v-if="event.internal_note" class="history-message history-internal"><span>Внутренняя заметка</span><p>{{ event.internal_note }}</p></div>
            </li>
          </ol>
          <p v-else class="muted">Изменений пока нет.</p>
        </div>
      </template>
    </section>
  </div>
</template>
