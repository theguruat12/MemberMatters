<template>
  <div class="profile-form">
    <q-form ref="formRef" @submit="onSubmit">
      <p class="text-caption q-mb-md">{{ $t('form.allFieldsRequired') }}</p>

      <q-banner
        v-if="!canEditBasicDetails"
        rounded
        class="bg-blue text-white q-mb-md"
      >
        {{ $t('form.basicDetailsLocked') }}
      </q-banner>

      <q-input
        v-model="form.email"
        outlined
        type="email"
        :label="requiredLabel($t('form.email'))"
        :readonly="!canEditBasicDetails || !canEditEmail"
        lazy-rules
        :rules="[(val) => validateEmail(val) || $t('validation.invalidEmail')]"
      >
        <q-tooltip v-if="!canEditEmail && canEditBasicDetails">
          {{ $t('form.emailChangeContactAdmin') }}
        </q-tooltip>
      </q-input>

      <q-input
        v-model="form.firstName"
        outlined
        :label="requiredLabel($t('form.firstName'))"
        :readonly="!canEditBasicDetails"
        lazy-rules
        :rules="[
          (val) => validateNotEmpty(val) || $t('validation.cannotBeEmpty'),
        ]"
      />

      <q-input
        v-model="form.lastName"
        outlined
        :label="requiredLabel($t('form.lastName'))"
        :readonly="!canEditBasicDetails"
        lazy-rules
        :rules="[
          (val) => validateNotEmpty(val) || $t('validation.cannotBeEmpty'),
        ]"
      />

      <q-input
        v-model="form.phone"
        outlined
        type="tel"
        :label="requiredLabel($t('form.mobile'))"
        :readonly="!canEditBasicDetails"
        lazy-rules
        :rules="[
          (val) => validateNotEmpty(val) || $t('validation.cannotBeEmpty'),
          (val) =>
            validatePhone(val, phoneRegion) || $t('validation.invalidPhone'),
        ]"
      />

      <q-input
        v-model="form.screenName"
        outlined
        :label="
          requiredLabel(
            $t('form.screenName'),
            features?.signup?.requireScreenName !== false
          )
        "
        lazy-rules
        :rules="
          features?.signup?.requireScreenName !== false
            ? [(val) => validateNotEmpty(val) || $t('validation.cannotBeEmpty')]
            : []
        "
      />

      <q-input
        v-if="features?.signup?.collectVehicleRegistrationPlate"
        v-model="form.vehicleRegistrationPlate"
        outlined
        :label="$t('form.vehicleRegistrationPlate')"
        lazy-rules
        :rules="[(val) => validateMax30(val) || $t('validation.max30')]"
      />

      <!-- Optional, and not locked with the basic details: it's the member's
           own choice, like the screen name. -->
      <q-input
        v-if="showDiscordHandle"
        v-model="form.discordHandle"
        outlined
        :maxlength="100"
        :label="$t(discordHandleLabel.key, discordHandleLabel.params ?? {})"
      />

      <template v-if="showEmergencyContact">
        <div class="text-subtitle1 q-mt-sm q-mb-sm">
          {{ $t('form.emergencyContact') }}
        </div>

        <q-input
          v-model="form.emergencyContactName"
          outlined
          :readonly="!canEditBasicDetails"
          :maxlength="100"
          :label="
            requiredLabel(
              $t('form.emergencyContactName'),
              requireEmergencyContact
            )
          "
          lazy-rules
          :rules="
            requireEmergencyContact
              ? [
                  (val) =>
                    validateNotEmpty((val ?? '').trim()) ||
                    $t('validation.cannotBeEmpty'),
                ]
              : []
          "
        />

        <q-input
          v-model="form.emergencyContactPhone"
          outlined
          :readonly="!canEditBasicDetails"
          type="tel"
          :maxlength="20"
          :label="
            requiredLabel(
              $t('form.emergencyContactPhone'),
              requireEmergencyContact
            )
          "
          lazy-rules
          :rules="[
            (val) =>
              !requireEmergencyContact ||
              validateNotEmpty((val ?? '').trim()) ||
              $t('validation.cannotBeEmpty'),
            (val) =>
              validatePhone(val, phoneRegion) ||
              $t('validation.invalidEmergencyContactPhone'),
          ]"
        />

        <q-input
          v-model="form.emergencyContactRelationship"
          outlined
          :readonly="!canEditBasicDetails"
          :maxlength="50"
          :label="$t('form.emergencyContactRelationship')"
        />
      </template>

      <q-banner v-if="success" class="bg-positive text-white q-mt-md">
        {{ $t('form.saved') }}
      </q-banner>

      <q-banner v-if="errorMessageKey" class="bg-negative text-white q-mt-md">
        {{ $t(errorMessageKey) }}
      </q-banner>

      <q-banner v-else-if="genericError" class="bg-negative text-white q-mt-md">
        {{ $t('error.requestFailed') }}
      </q-banner>

      <q-btn
        :label="$t('button.submit')"
        type="submit"
        color="primary"
        class="full-width q-mt-md"
        :loading="saving"
        :disable="saving || !isDirty"
      />
    </q-form>
  </div>
</template>

<script>
import { mapGetters, mapActions } from 'vuex';
import { parsePhoneNumberFromString } from 'libphonenumber-js';
import formMixin from '../mixins/formMixin';
import { showEmergencyContact } from '../utils/emergencyContact';
import {
  discordHandleLabel,
  showDiscordHandle,
} from '../utils/instantMessaging';

export default {
  name: 'ProfileForm',
  mixins: [formMixin],
  data() {
    return {
      form: {
        email: '',
        firstName: '',
        lastName: '',
        phone: '',
        screenName: '',
        vehicleRegistrationPlate: '',
        emergencyContactName: '',
        emergencyContactPhone: '',
        emergencyContactRelationship: '',
        discordHandle: '',
      },
      initialFormSnapshot: '',
      saving: false,
      success: false,
      genericError: false,
      errorMessageKey: null,
    };
  },
  computed: {
    ...mapGetters('profile', ['profile']),
    ...mapGetters('config', ['features']),
    isDirty() {
      return JSON.stringify(this.form) !== this.initialFormSnapshot;
    },
    canEditBasicDetails() {
      return this.features?.profile?.canEditBasicDetails !== false;
    },
    canEditEmail() {
      return this.features?.profile?.canEditEmail !== false;
    },
    // Match backend: parse national-format with PROFILE_DEFAULT_PHONE_REGION.
    phoneRegion() {
      return this.features?.signup?.defaultPhoneRegion || 'AU';
    },
    collectEmergencyContactInfo() {
      return this.features?.signup?.collectEmergencyContactInfo === true;
    },
    // Also shown when the site has stopped collecting but the member still
    // has one, so they can correct or remove it.
    showEmergencyContact() {
      return showEmergencyContact(
        this.collectEmergencyContactInfo,
        this.profile ?? {}
      );
    },
    instantMessagingPlatform() {
      return this.features?.profile?.instantMessagingPlatform;
    },
    // Also shown when the site no longer names a platform but the member
    // still has a handle, so they can correct or remove it.
    showDiscordHandle() {
      return showDiscordHandle(
        this.instantMessagingPlatform,
        this.profile?.discordHandle
      );
    },
    discordHandleLabel() {
      return discordHandleLabel(this.instantMessagingPlatform);
    },
    // Collected means required, but it's locked with the basic details and
    // can't be demanded of a member who can't edit it.
    requireEmergencyContact() {
      return this.collectEmergencyContactInfo && this.canEditBasicDetails;
    },
  },
  methods: {
    ...mapActions('profile', ['getProfile']),
    loadInitialForm() {
      this.form.email = this.profile.email ?? '';
      this.form.firstName = this.profile.firstName ?? '';
      this.form.lastName = this.profile.lastName ?? '';
      this.form.phone = this.profile.phone ?? '';
      this.form.screenName = this.profile.screenName ?? '';
      this.form.vehicleRegistrationPlate =
        this.profile.vehicleRegistrationPlate ?? '';
      this.form.emergencyContactName = this.profile.emergencyContactName ?? '';
      this.form.emergencyContactPhone =
        this.profile.emergencyContactPhone ?? '';
      this.form.emergencyContactRelationship =
        this.profile.emergencyContactRelationship ?? '';
      this.form.discordHandle = this.profile.discordHandle ?? '';
      this.initialFormSnapshot = JSON.stringify(this.form);
    },
    onSubmit() {
      this.success = false;
      this.genericError = false;
      this.errorMessageKey = null;
      this.saving = true;

      // Normalise to E.164 before posting; the backend re-validates.
      const phone = this.form.phone
        ? (parsePhoneNumberFromString(
            this.form.phone,
            this.phoneRegion
          )?.format('E.164') ?? this.form.phone)
        : this.form.phone;

      this.$axios
        .put('/api/profile/', { ...this.form, phone })
        .then(() => {
          this.success = true;
          this.getProfile();
        })
        .catch((err) => {
          const message = err?.response?.data?.message;
          const status = err?.response?.status;
          if ((status === 409 || status === 400) && message) {
            this.errorMessageKey = message;
          } else {
            this.genericError = true;
          }
        })
        .finally(() => {
          this.saving = false;
        });
    },
  },
  watch: {
    profile() {
      this.loadInitialForm();
    },
    form: {
      deep: true,
      handler() {
        if (!this.isDirty) return;
        this.success = false;
        this.genericError = false;
        this.errorMessageKey = null;
      },
    },
  },
  beforeMount() {
    this.loadInitialForm();
  },
};
</script>

<style lang="sass">
.profile-form
  max-width: $maxWidthMedium
  width: 100%
</style>
