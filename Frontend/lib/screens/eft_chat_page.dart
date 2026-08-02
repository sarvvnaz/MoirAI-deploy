import 'package:flutter/material.dart';
import '../data/study_steps.dart';
import '../services/api_service.dart';
import '../theme/app_colors.dart';
import '../widgets/study_scaffold.dart';
import 'manual_eft_entry_page.dart';
import 'prepare_page.dart';

/// EFT chat step (work step 12): a guided conversation that walks the
/// participant through building a vivid future episode. A vertical checklist
/// of the 7 questions sits beside the chat and checks off as answers land, so
/// the participant always knows where they are.
class EFTChatPage extends StatefulWidget {
  final int userId;
  const EFTChatPage({super.key, required this.userId});

  @override
  State<EFTChatPage> createState() => _EFTChatPageState();
}

class _EFTChatPageState extends State<EFTChatPage> {
  // Short labels for the checklist rail — must match the backend QUESTIONS
  // order (eft_chat_service_v2.py).
  static const List<String> _questionLabels = [
    'هدف',
    'مکان',
    'زمان',
    'کار',
    'اطراف',
    'افراد',
    'احساس',
  ];

  final List<Map<String, String>> _messages = [];
  final TextEditingController _inputController = TextEditingController();
  final ScrollController _scrollController = ScrollController();

  List<bool> _collected = List.filled(7, false);
  int _activeIndex = 0;
  bool _needsUser = true;
  bool _canStart = false;
  bool _loading = false;

  @override
  void initState() {
    super.initState();
    _sendToServer(message: '', reset: true);
  }

  @override
  void dispose() {
    _inputController.dispose();
    _scrollController.dispose();
    super.dispose();
  }

  void _addMessage(String sender, String text) {
    final wasFirst = _messages.isEmpty;
    setState(() => _messages.add({'sender': sender, 'text': text}));
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!_scrollController.hasClients) return;
      // The first message (the long intro) starts from the TOP so its
      // beginning isn't cut off; later messages scroll to the bottom.
      _scrollController.animateTo(
        wasFirst ? 0 : _scrollController.position.maxScrollExtent + 80,
        duration: const Duration(milliseconds: 250),
        curve: Curves.easeOut,
      );
    });
  }

  Future<void> _sendToServer(
      {required String message, bool reset = false}) async {
    if (!mounted) return;
    setState(() => _loading = true);
    try {
      final res = await ApiService.eftChat({
        'uid': widget.userId.toString(),
        'message': message,
        'reset': reset,
      });
      if (res == null) {
        _addMessage('bot', 'مشکلی در ارتباط با سرور رخ داد. دوباره تلاش کن.');
        return;
      }
      final bot = (res['bot'] as String?) ?? '';
      final collected = (res['collected'] as List?)
              ?.map((e) => e == true)
              .toList() ??
          _collected;
      setState(() {
        _needsUser = (res['needs_user'] as bool?) ?? true;
        _canStart = (res['can_start_session'] as bool?) ?? false;
        _activeIndex = (res['question_index'] as num?)?.toInt() ?? _activeIndex;
        if (collected.length == _questionLabels.length) _collected = collected;
      });
      if (bot.trim().isNotEmpty) _addMessage('bot', bot);
    } catch (e) {
      _addMessage('bot', 'خطایی رخ داد: $e');
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _handleSend() async {
    final text = _inputController.text.trim();
    if (text.isEmpty || !_needsUser || _loading) return;
    _inputController.clear();
    _addMessage('user', text);
    await _sendToServer(message: text);
  }

  void _goNext() {
    Navigator.of(context).pushReplacement(
      MaterialPageRoute(builder: (_) => PreparePage(userId: widget.userId)),
    );
  }

  /// Manual fallback, offered only while the chat is unsubmitted. Pushed (not
  /// replaced) so «بازگشت به گفتگو» lands back on this live conversation with
  /// its messages intact. If they SUBMIT there, that page clears the stack —
  /// so arriving back here always means they chose to keep chatting.
  Future<void> _openManualEntry() async {
    await Navigator.of(context).push(
      MaterialPageRoute(
        builder: (_) => ManualEftEntryPage(userId: widget.userId),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final compact = MediaQuery.of(context).size.width < 640;
    return StudyScaffold(
      currentStep: StudyStep.chat,
      bottomBar: Row(
        children: [
          if (_loading)
            const SizedBox(
              width: 18,
              height: 18,
              child: CircularProgressIndicator(strokeWidth: 2.5),
            ),
          const SizedBox(width: 8),
          Text(
            _canStart
                ? 'تصویر آینده‌ات آماده است ✅'
                : 'تکمیل‌شده: ${_collected.where((e) => e).length} از ${_questionLabels.length}',
            style: const TextStyle(fontSize: 13, color: AppColors.navy),
          ),
          const Spacer(),
          SizedBox(
            width: 150,
            child: StudyPrimaryButton(
              label: 'ادامه',
              // Enabled only after the episode is confirmed.
              onPressed: _canStart ? _goNext : null,
            ),
          ),
        ],
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          if (!compact) _buildRail(),
          Expanded(child: _buildChatColumn(compact)),
        ],
      ),
    );
  }

  // ── vertical checklist rail ────────────────────────────────
  Widget _buildRail() {
    return Container(
      width: 150,
      color: AppColors.navy,
      padding: const EdgeInsets.symmetric(vertical: 18, horizontal: 12),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          const Text(
            'قدم‌ها',
            textAlign: TextAlign.center,
            style: TextStyle(
                color: Colors.white,
                fontSize: 13,
                fontWeight: FontWeight.bold),
          ),
          const SizedBox(height: 14),
          for (int i = 0; i < _questionLabels.length; i++)
            _railItem(i),
        ],
      ),
    );
  }

  Widget _railItem(int i) {
    final done = _collected[i];
    final current = !done && i == _activeIndex && !_canStart;
    final Color dotColor =
        done ? AppColors.mint : (current ? Colors.white : Colors.white24);
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 6),
      child: Row(
        children: [
          AnimatedContainer(
            duration: const Duration(milliseconds: 250),
            width: 22,
            height: 22,
            decoration: BoxDecoration(
              color: done ? AppColors.mint : Colors.transparent,
              shape: BoxShape.circle,
              border: Border.all(color: dotColor, width: 2),
              boxShadow: current
                  ? [
                      BoxShadow(
                          color: Colors.white.withOpacity(0.5),
                          blurRadius: 8,
                          spreadRadius: 1)
                    ]
                  : null,
            ),
            child: done
                ? const Icon(Icons.check, size: 14, color: AppColors.navy)
                : (current
                    ? const Center(
                        child: SizedBox(
                          width: 7,
                          height: 7,
                          child: DecoratedBox(
                            decoration: BoxDecoration(
                                color: Colors.white, shape: BoxShape.circle),
                          ),
                        ),
                      )
                    : null),
          ),
          const SizedBox(width: 10),
          Expanded(
            child: Text(
              _questionLabels[i],
              style: TextStyle(
                color: done
                    ? AppColors.mint
                    : (current ? Colors.white : Colors.white54),
                fontSize: 13.5,
                fontWeight:
                    current ? FontWeight.bold : FontWeight.normal,
              ),
            ),
          ),
        ],
      ),
    );
  }

  // ── chat column ────────────────────────────────────────────
  Widget _buildChatColumn(bool compact) {
    return Column(
      children: [
        // Compact screens: show a slim progress strip instead of the rail.
        if (compact)
          Container(
            color: AppColors.navy,
            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
            child: Row(
              mainAxisAlignment: MainAxisAlignment.spaceEvenly,
              children: [
                for (int i = 0; i < 7; i++)
                  Icon(
                    _collected[i]
                        ? Icons.check_circle
                        : (i == _activeIndex && !_canStart
                            ? Icons.radio_button_checked
                            : Icons.radio_button_unchecked),
                    size: 18,
                    color: _collected[i]
                        ? AppColors.mint
                        : (i == _activeIndex && !_canStart
                            ? Colors.white
                            : Colors.white24),
                  ),
              ],
            ),
          ),
        Expanded(
          child: ListView.builder(
            controller: _scrollController,
            padding: const EdgeInsets.all(16),
            itemCount: _messages.length,
            itemBuilder: (context, index) {
              final msg = _messages[index];
              final isBot = msg['sender'] == 'bot';
              return Align(
                alignment:
                    isBot ? Alignment.centerRight : Alignment.centerLeft,
                child: Container(
                  margin: const EdgeInsets.symmetric(vertical: 5),
                  padding:
                      const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
                  constraints: const BoxConstraints(maxWidth: 460),
                  decoration: BoxDecoration(
                    color: isBot ? Colors.white : AppColors.purple,
                    borderRadius: BorderRadius.circular(14),
                  ),
                  child: Text(
                    msg['text'] ?? '',
                    style: TextStyle(
                      fontSize: 15,
                      height: 1.8,
                      color: isBot ? AppColors.navy : Colors.white,
                    ),
                  ),
                ),
              );
            },
          ),
        ),
        if (_needsUser)
          Container(
            padding: const EdgeInsets.all(10),
            color: Colors.white,
            child: Row(
              children: [
                Expanded(
                  child: TextField(
                    controller: _inputController,
                    onSubmitted: (_) => _handleSend(),
                    textInputAction: TextInputAction.send,
                    decoration: InputDecoration(
                      hintText: 'پاسخ خود را بنویس...',
                      filled: true,
                      fillColor: AppColors.lavender,
                      border: OutlineInputBorder(
                        borderRadius: BorderRadius.circular(12),
                        borderSide: BorderSide.none,
                      ),
                      contentPadding: const EdgeInsets.symmetric(
                          horizontal: 14, vertical: 10),
                    ),
                  ),
                ),
                const SizedBox(width: 8),
                IconButton(
                  icon:
                      const Icon(Icons.send_rounded, color: AppColors.purple),
                  onPressed: _loading ? null : _handleSend,
                ),
              ],
            ),
          )
        else if (_canStart)
          Container(
            padding: const EdgeInsets.all(14),
            color: Colors.white,
            child: Text(
              'وقتی آماده بودی، دکمه‌ی «ادامه» را بزن 🌱',
              textAlign: TextAlign.center,
              style: TextStyle(
                  fontSize: 14, color: AppColors.navy.withOpacity(0.7)),
            ),
          ),
        // Escape hatch — disappears for good once the episode is submitted
        // (through either path), since the two are mutually exclusive.
        if (!_canStart)
          Container(
            width: double.infinity,
            color: Colors.white,
            padding: const EdgeInsets.only(bottom: 10, left: 10, right: 10),
            child: Center(
              child: TextButton(
                onPressed: _loading ? null : _openManualEntry,
                style: TextButton.styleFrom(
                  padding: const EdgeInsets.symmetric(
                      horizontal: 10, vertical: 4),
                  minimumSize: Size.zero,
                  tapTargetSize: MaterialTapTargetSize.shrinkWrap,
                ),
                child: Text(
                  'گفتگو کمکت نمی‌کنه؟ پاسخ‌ها رو دستی بنویس ',
                  style: TextStyle(
                    fontSize: 12.5,
                    color: AppColors.purple.withOpacity(0.85),
                    decoration: TextDecoration.underline,
                  ),
                ),
              ),
            ),
          ),
      ],
    );
  }
}
