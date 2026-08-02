import 'package:flutter/material.dart';
import '../screens/baseline_profile_page.dart';
import '../screens/done_page.dart';
import '../screens/eft_chat_page.dart';
import '../screens/final_feedback_page.dart';
import '../screens/study_session_page.dart';
import 'api_service.dart';

/// Maps the backend participant state (GET /api/participant/state) to the
/// screen the participant should resume at after logging in.
class FlowRouter {
  static Future<Widget> resolveNextScreen(int userId) async {
    final state = await ApiService.getParticipantState();
    final stage = state?['stage'] as String?;

    switch (stage) {
      case 'eft_chat':
        return EFTChatPage(userId: userId);
      case 'session1':
      case 'session2':
        return StudySessionPage(userId: userId);
      case 'feedback':
        return FinalFeedbackPage(userId: userId);
      case 'done':
        return const DonePage();
      case 'profile':
      default:
        // New participant, or state fetch failed: start from the questionnaire.
        return BaselineProfilePage(userId: userId);
    }
  }
}
