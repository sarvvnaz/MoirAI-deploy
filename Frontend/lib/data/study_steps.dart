/// The ordered steps of the study flow, defined once so the stepper,
/// router and pages all agree.
enum StudyStep {
  start, // login / first-time entry
  intro, // fun research intro
  consent, // short consent + anonymity
  account, // anonymous account creation (code + password)
  questionnaire, // baseline research questionnaire
  chat, // EFT chat
  prepare, // feedback while reminders generate
  study, // reading session + quiz
  finish, // final feedback + done
}

const Map<StudyStep, String> studyStepLabels = {
  StudyStep.start: 'شروع',
  StudyStep.intro: 'آشنایی',
  StudyStep.consent: 'رضایت',
  StudyStep.account: 'حساب',
  StudyStep.questionnaire: 'پرسشنامه',
  StudyStep.chat: 'گفتگو',
  StudyStep.prepare: 'آماده‌سازی',
  StudyStep.study: 'مطالعه',
  StudyStep.finish: 'پایان',
};
