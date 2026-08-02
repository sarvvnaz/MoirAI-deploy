// main.dart — Flutter Web entry point
import 'package:flutter/foundation.dart' show kDebugMode;
import 'package:flutter/material.dart';
import 'screens/consent_page.dart';
import 'screens/intro_page.dart';
import 'screens/login_page.dart';
import 'screens/signup_page.dart';
import 'screens/start_page.dart';
// Debug-only imports (see debug routes below).
import 'screens/baseline_profile_page.dart';
import 'screens/debug_eft_entry_page.dart';
import 'screens/eft_chat_page.dart';
import 'screens/final_feedback_page.dart';
import 'screens/prepare_page.dart';
import 'screens/study_session_page.dart';
import 'theme/app_colors.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();


  runApp(const MoiraiApp());
}

class MoiraiApp extends StatelessWidget {
  const MoiraiApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'MoirAI Demo',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        useMaterial3: true,
        scaffoldBackgroundColor: AppColors.lavender,
        colorScheme: ColorScheme.fromSeed(
          seedColor: AppColors.purple,
          primary: AppColors.purple,
          secondary: AppColors.mint,
          surface: Colors.white,
          onPrimary: Colors.white,
          onSurface: AppColors.navy,
        ),
        appBarTheme: const AppBarTheme(
          backgroundColor: AppColors.purple,
          foregroundColor: Colors.white,
          elevation: 0,
        ),
        elevatedButtonTheme: ElevatedButtonThemeData(
          style: ElevatedButton.styleFrom(
            backgroundColor: AppColors.purple,
            foregroundColor: Colors.white,
            shape: RoundedRectangleBorder(
              borderRadius: BorderRadius.circular(12),
            ),
          ),
        ),
        progressIndicatorTheme: const ProgressIndicatorThemeData(
          color: AppColors.purple,
        ),
        inputDecorationTheme: InputDecorationTheme(
          filled: true,
          fillColor: Colors.white,
          border: OutlineInputBorder(
            borderRadius: BorderRadius.circular(12),
          ),
        ),
      ),
      // No initialRoute: on web, Flutter reads the route from the URL
      // (e.g. /#/debug-study), falling back to '/'.
      routes: {
        '/': (_) => const StartPage(),
        '/intro': (_) => const IntroPage(),
        '/consent': (_) => const ConsentPage(),
        '/login': (_) => const LoginPage(),
        '/signup': (_) => const SignUpPage(),

        // Debug routes remain available in local debug builds, but are not
        // exposed in the production release used by participants.
        if (kDebugMode) ...{
          '/debug-questionnaire': (_) =>
              const BaselineProfilePage(userId: 0),
          '/debug-chat': (_) => const EFTChatPage(userId: 0),
          '/debug-prepare': (_) => const PreparePage(userId: 0),
          '/debug-study': (_) => const StudySessionPage(userId: 0),
          '/debug-final': (_) => const FinalFeedbackPage(userId: 0),
          '/debug-eft-entry': (_) => const DebugEftEntryPage(),
        },

        // Baseline profile and EFT chat routes used in the new study flow
        //'/baseline_profile': (_) => BaselineProfilePage(userId: 0),
        //'/eft_chat': (_) => EFTChatPage(userId: 0),
        //'/break': (_) => BreakPage(
        //      userId: 0,
        //      breakDuration: const Duration(seconds: 10),
        //      sessionId: 0,
        //    ),
        //'/feedback': (_) => FeedbackPage(
        //      userId: 0,
        //      sessionNumber: 0,
        //    ),
        //'/task': (_) => TaskPage(
        //      userId: 0,
        //      sessionId: 0,
        //      sessionNumber: 0,
        //    ),
      },
    );
  }
}
