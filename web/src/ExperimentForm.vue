<script setup>
import { computed, onMounted, ref } from 'vue'
import { Check, FlaskConical, X } from '@lucide/vue'

const props = defineProps({
  initial: { type: Object, required: true },
  metrics: { type: Array, required: true },
  busy: Boolean,
  error: { type: String, default: '' },
})
const emit = defineEmits(['close', 'save'])
const dialog = ref(null)
const model = ref(JSON.parse(JSON.stringify(props.initial)))
const weightA = computed({
  get: () => model.value.variants[0].weight,
  set: (value) => {
    model.value.variants[0].weight = Number(value)
    model.value.variants[1].weight = 100 - Number(value)
  },
})
const selectedMetrics = computed(() => props.metrics.filter((metric) => model.value.metrics.includes(metric.id)))

onMounted(() => dialog.value.showModal())

function selectMetric(id, checked) {
  if (checked) {
    model.value.metrics.push(id)
  } else {
    model.value.metrics = model.value.metrics.filter((other) => other !== id)
  }
  if (!model.value.metrics.includes(model.value.primary_metric)) {
    model.value.primary_metric = model.value.metrics[0] || ''
  }
}

function save() {
  const { name, hypothesis, variants, metrics, primary_metric } = model.value
  if (!metrics.length) return
  emit('save', { name: name.trim(), hypothesis: hypothesis.trim(), variants, metrics, primary_metric })
}
</script>

<template>
  <dialog
    ref="dialog"
    class="experiment-dialog"
    aria-labelledby="form-title"
    @cancel.prevent="emit('close')"
    @click.self="emit('close')"
  >
    <form class="drawer" @submit.prevent="save">
      <header class="drawer-header">
        <div class="section-title">
          <div class="template-icon accent-blue"><FlaskConical :size="21" aria-hidden="true" /></div>
          <div>
            <h2 id="form-title">{{ initial.id ? 'Настроить эксперимент' : 'Новый эксперимент' }}</h2>
            <p>Параметры можно менять до запуска.</p>
          </div>
        </div>
        <button type="button" class="icon-button" aria-label="Закрыть" @click="emit('close')">
          <X :size="22" aria-hidden="true" />
        </button>
      </header>

      <div class="drawer-content">
        <section class="form-section">
          <label class="field-label" for="experiment-name">Название</label>
          <input id="experiment-name" v-model="model.name" autofocus required maxlength="120" placeholder="Например, ИИ против менеджера">
          <label class="field-label" for="experiment-hypothesis">Гипотеза <span class="muted">· необязательно</span></label>
          <textarea id="experiment-hypothesis" v-model="model.hypothesis" maxlength="1000" rows="2" placeholder="Какое изменение вы ожидаете и почему?" />
        </section>

        <section class="form-section">
          <h3>Варианты и распределение</h3>
          <div class="split-preview">
            <span class="group-pill group-a">A · {{ weightA }}%</span>
            <input id="split-a" v-model.number="weightA" type="range" min="1" max="99" aria-label="Доля группы A">
            <span class="group-pill group-b">B · {{ 100 - weightA }}%</span>
          </div>
          <div class="variant-fields">
            <div v-for="variant in model.variants" :key="variant.id" class="variant-field">
              <span class="group-pill" :class="'group-' + variant.id">Группа {{ variant.id.toUpperCase() }}</span>
              <label class="field-label" :for="'variant-' + variant.id">Название группы</label>
              <input :id="'variant-' + variant.id" v-model.trim="variant.name" required maxlength="80">
              <label class="field-label" :for="'mode-' + variant.id">Кто отвечает</label>
              <select :id="'mode-' + variant.id" v-model="variant.mode">
                <option value="ai">ИИ-ассистент</option>
                <option value="human">Менеджер</option>
              </select>
              <label class="field-label" :for="'delay-' + variant.id">Задержка, сек.</label>
              <input :id="'delay-' + variant.id" v-model.number="variant.delay_seconds" aria-describedby="delay-help" type="number" step="1" min="0" max="3600" required>
            </div>
          </div>
          <p id="delay-help" class="field-help">Отсчитывается от сообщения. В группе ИИ задерживает начало генерации, в группе менеджера — уведомление о новом чате.</p>
        </section>

        <section class="form-section">
          <h3>Метрики</h3>
          <div class="metric-options">
            <label v-for="metric in metrics" :key="metric.id" class="metric-option">
              <input type="checkbox" :checked="model.metrics.includes(metric.id)" @change="selectMetric(metric.id, $event.target.checked)">
              <span class="custom-check"><Check :size="13" aria-hidden="true" /></span>
              <span>
                <strong>{{ metric.label }}</strong>
                <small>{{ metric.description }}</small>
              </span>
            </label>
          </div>
          <label class="field-label" for="primary-metric">Основная метрика</label>
          <select id="primary-metric" v-model="model.primary_metric" :disabled="!selectedMetrics.length" required>
            <option v-if="!selectedMetrics.length" value="">Выберите метрику</option>
            <option v-for="metric in selectedMetrics" :key="metric.id" :value="metric.id">{{ metric.label }}</option>
          </select>
        </section>
      </div>

      <footer class="drawer-footer">
        <p v-if="error" class="inline-error" role="alert">{{ error }}</p>
        <div class="button-row">
          <button type="button" class="button button-outline" @click="emit('close')">Отмена</button>
          <button type="submit" class="button button-primary" :disabled="busy || !model.metrics.length">
            {{ busy ? 'Сохранение…' : initial.id ? 'Сохранить' : 'Создать черновик' }}
          </button>
        </div>
      </footer>
    </form>
  </dialog>
</template>
