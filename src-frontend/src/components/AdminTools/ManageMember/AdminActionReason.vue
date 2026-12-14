<template>
  <q-input
    :model-value="modelValue"
    type="textarea"
    autogrow
    outlined
    :label="
      required
        ? $t('adminTools.reasonLabel')
        : $t('adminTools.reasonOptionalLabel')
    "
    :hint="$t('adminTools.reasonHint')"
    :rules="[
      (value) =>
        !reasonIsMissing(value ?? '', required) ||
        $t('adminTools.reasonRequired'),
    ]"
    lazy-rules
    @update:model-value="(value) => $emit('update:modelValue', value ?? '')"
  />
</template>

<script lang="ts">
import { defineComponent } from 'vue';
import { reasonIsMissing } from '../../../utils/adminActions';

// The reason field on the admin member action dialogs. Required while the
// REQUIRE_ADMIN_ACTION_REASON setting is on, optional otherwise.
export default defineComponent({
  name: 'AdminActionReason',
  props: {
    modelValue: {
      type: String,
      default: '',
    },
    required: {
      type: Boolean,
      default: false,
    },
  },
  emits: ['update:modelValue'],
  methods: {
    reasonIsMissing,
  },
});
</script>
