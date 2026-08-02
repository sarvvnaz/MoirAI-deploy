import 'package:flutter/material.dart';
import '../data/study_steps.dart';
import '../services/api_service.dart';
import '../theme/app_colors.dart';
import '../widgets/study_scaffold.dart';
import 'extension_setup_page.dart';

/// Preparation step: while the participant's 3 reminder images + notes are
/// generated from their confirmed EFT episode, they answer feedback about
/// the chatbot / imagining experience with dragging bars (sliders).
class PreparePage extends StatefulWidget {
  final int userId;
  const PreparePage({super.key, required this.userId});

  @override
  State<PreparePage> createState() => _PreparePageState();
}

class _PreparePageState extends State<PreparePage> {
  // Feedback sliders (1..7), start unset (null) so we can detect skipping.
  double? _vividness;
  double? _ease;
  double? _connection;
  double? _chatExperience;

  bool _sending = false;

  // Real reminder generation status.
  bool _generating = true;
  bool _generationFailed = false;
  String? _previewImageUrl;

  @override
  void initState() {
    super.initState();
    _prepareReminderPipeline();
  }

  /// Connects the browser extension, then generates the 3 personalized
  /// reminder images + cues from the participant's confirmed EFT episode
  /// (work step 10, wired into the real flow).
  Future<void> _prepareReminderPipeline() async {
    setState(() {
      _generating = true;
      _generationFailed = false;
    });
    // One highly-relevant image (rotation of 3 disabled — extra angles
    // produced unsettling/irrelevant results). Bump back up only if needed.
    final body = await ApiService.generateReminderSet(count: 1);
    final assets = (body?['assets'] as List?)?.cast<Map<String, dynamic>>();
    if (mounted) {
      setState(() {
        _generating = false;
        _generationFailed = assets == null || assets.isEmpty;
        if (assets != null && assets.isNotEmpty) {
          final url = assets.first['image_url'] as String?;
          _previewImageUrl =
              url == null ? null : ApiService.resolveBackendUrl(url);
        }
      });
    }
  }

  Future<void> _goNext() async {
    // CURRENT PHASE: feedback is skippable — send what exists, then continue.
    setState(() => _sending = true);
    try {
      final answered = <String, dynamic>{
        if (_vividness != null) 'vividness': _vividness!.round(),
        if (_ease != null) 'imagining_ease': _ease!.round(),
        if (_connection != null) 'future_self_connection': _connection!.round(),
        if (_chatExperience != null)
          'chat_experience': _chatExperience!.round(),
      };
      if (answered.isNotEmpty) {
        await ApiService.logEvent(widget.userId, 'eft_feedback', answered);
      }
    } catch (_) {
      // Never block the study on feedback logging.
    } finally {
      if (mounted) setState(() => _sending = false);
    }
    if (!mounted) return;
    Navigator.of(context).pushReplacement(
      MaterialPageRoute(
        builder: (_) => ExtensionSetupPage(userId: widget.userId),
      ),
    );
  }

  Widget _slider(String label, double? value, ValueChanged<double> onChanged,
      {String low = 'کم', String high = 'زیاد'}) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          label,
          style: const TextStyle(
              fontSize: 15,
              fontWeight: FontWeight.w600,
              color: AppColors.navy),
        ),
        Row(
          children: [
            Text(low,
                style: TextStyle(
                    fontSize: 12, color: AppColors.navy.withOpacity(0.6))),
            Expanded(
              child: Slider(
                value: value ?? 4,
                min: 1,
                max: 7,
                divisions: 6,
                label: (value ?? 4).round().toString(),
                activeColor: AppColors.purple,
                inactiveColor: AppColors.purple.withOpacity(0.2),
                onChanged: onChanged,
              ),
            ),
            Text(high,
                style: TextStyle(
                    fontSize: 12, color: AppColors.navy.withOpacity(0.6))),
          ],
        ),
        const SizedBox(height: 6),
      ],
    );
  }

  @override
  Widget build(BuildContext context) {
    return StudyScaffold(
      currentStep: StudyStep.prepare,
      bottomBar: Row(
        children: [
          const Spacer(),
          SizedBox(
            width: 190,
            child: StudyPrimaryButton(
              label: 'ادامه',
              busy: _sending,
              onPressed: _goNext,
            ),
          ),
        ],
      ),
      child: SingleChildScrollView(
        padding: const EdgeInsets.all(28),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            // ── Generation status (real) ──
            Container(
              padding: const EdgeInsets.all(16),
              decoration: BoxDecoration(
                color: Colors.white,
                borderRadius: BorderRadius.circular(14),
              ),
              child: Row(
                children: [
                  if (_generating)
                    const SizedBox(
                      width: 26,
                      height: 26,
                      child: CircularProgressIndicator(
                          color: AppColors.mint, strokeWidth: 3),
                    )
                  else if (_generationFailed)
                    const Icon(Icons.info_outline,
                        color: AppColors.purple, size: 26)
                  else if (_previewImageUrl != null)
                    ClipRRect(
                      borderRadius: BorderRadius.circular(8),
                      child: Image.network(_previewImageUrl!,
                          width: 44, height: 44, fit: BoxFit.cover),
                    )
                  else
                    const Icon(Icons.check_circle_rounded,
                        color: AppColors.mint, size: 26),
                  const SizedBox(width: 14),
                  Expanded(
                    child: Text(
                      _generating
                          ? 'در همین لحظه، یادآورهای شخصی تو در حال ساخته شدن هستند... 🎨'
                          : (_generationFailed
                              ? 'ساخت یادآورها الان جواب نداد؛ نگران نباش، یک یادآور پیش‌فرض جایگزینش شد.'
                              : 'یادآورهای شخصی‌ات آماده‌ان ✅'),
                      style: const TextStyle(
                          fontSize: 14.5,
                          height: 1.7,
                          color: AppColors.navy),
                    ),
                  ),
                ],
              ),
            ),
            const SizedBox(height: 16),

            const Text(
              'تا آماده می‌شوند، بگو تجربه‌ات چطور بود 💭',
              style: TextStyle(
                  fontSize: 18,
                  fontWeight: FontWeight.bold,
                  color: AppColors.navy),
            ),
            const SizedBox(height: 16),
            _slider('تصویری که از آینده‌ات ساختی چقدر واضح و زنده بود؟',
                _vividness, (v) => setState(() => _vividness = v)),
            _slider('تصور کردن آن لحظه چقدر برایت آسان بود؟', _ease,
                (v) => setState(() => _ease = v),
                low: 'سخت', high: 'آسان'),
            _slider('چقدر با «خودِ آینده‌ات» احساس نزدیکی کردی؟', _connection,
                (v) => setState(() => _connection = v)),
            _slider('گفتگو با راهنما چطور بود؟', _chatExperience,
                (v) => setState(() => _chatExperience = v),
                low: 'ضعیف', high: 'عالی'),
          ],
        ),
      ),
    );
  }
}
