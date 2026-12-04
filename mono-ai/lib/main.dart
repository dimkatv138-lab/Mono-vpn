import 'dart:convert';
import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';
import 'package:http/http.dart' as http;

const apiBaseUrl = String.fromEnvironment('API_BASE_URL', defaultValue: '');

void main() => runApp(const MonoAiApp());

class MonoAiApp extends StatelessWidget {
  const MonoAiApp({super.key});
  @override
  Widget build(BuildContext context) {
    const bg = Color(0xFF090A0D);
    return MaterialApp(
      debugShowCheckedModeBanner: false,
      title: 'MONO AI',
      theme: ThemeData(
        brightness: Brightness.dark,
        scaffoldBackgroundColor: bg,
        colorScheme: ColorScheme.fromSeed(seedColor: Colors.white, brightness: Brightness.dark),
        useMaterial3: true,
        inputDecorationTheme: InputDecorationTheme(
          filled: true, fillColor: const Color(0xFF17191F),
          border: OutlineInputBorder(borderRadius: BorderRadius.circular(18), borderSide: BorderSide.none),
          hintStyle: const TextStyle(color: Color(0xFF777B86)),
        ),
      ),
      home: const HomePage(),
    );
  }
}

class ChatMessage {
  ChatMessage(this.text, {this.user = false, this.imageData, this.imageUrl, this.videoUrl});
  final String text;
  final bool user;
  final String? imageData;
  final String? imageUrl;
  final String? videoUrl;
}

class HomePage extends StatefulWidget {
  const HomePage({super.key});
  @override
  State<HomePage> createState() => _HomePageState();
}

class _HomePageState extends State<HomePage> {
  final controller = TextEditingController();
  final scroll = ScrollController();
  final messages = <ChatMessage>[
    ChatMessage('Привет! Я MONO AI. Могу помогать с кодом, идеями и файлами. Выбери модель и напиши запрос.'),
  ];
  String provider = 'free';
  String mode = 'Чат';
  String? attachedName;
  String? attachedText;
  bool busy = false;

  Future<void> pickFile() async {
    final result = await FilePicker.platform.pickFiles(withData: true);
    if (result == null || result.files.isEmpty) return;
    final file = result.files.single;
    if (file.bytes == null) {
      showError('Не удалось прочитать файл на устройстве.');
      return;
    }
    setState(() { attachedName = file.name; attachedText = null; });
    if (apiBaseUrl.isEmpty) {
      setState(() => messages.add(ChatMessage('Файл выбран: ${file.name}. Для анализа подключи сервер MONO AI.')));
      return;
    }
    setState(() => busy = true);
    try {
      final upload = http.MultipartRequest('POST', Uri.parse('$apiBaseUrl/api/files'));
      upload.files.add(http.MultipartFile.fromBytes('file', file.bytes!, filename: file.name));
      final sent = await upload.send();
      final body = await sent.stream.bytesToString();
      final data = jsonDecode(body);
      if (sent.statusCode >= 400) throw Exception(data['detail'] ?? body);
      if (data['type'] == 'image') {
        final request = http.MultipartRequest('POST', Uri.parse('$apiBaseUrl/api/analyze-image'));
        request.fields['prompt'] = 'Подробно опиши изображение, распознай текст и важные детали. Отвечай по-русски.';
        request.files.add(http.MultipartFile.fromBytes('file', file.bytes!, filename: file.name));
        final imageSent = await request.send();
        final imageBody = await imageSent.stream.bytesToString();
        final imageData = jsonDecode(imageBody);
        if (imageSent.statusCode >= 400) throw Exception(imageData['detail'] ?? imageBody);
        setState(() => messages.add(ChatMessage('Анализ изображения ${file.name}:\n${imageData['reply'] ?? ''}')));
      } else {
        attachedText = data['extracted_text']?.toString() ?? '';
        setState(() => messages.add(ChatMessage('Файл загружен: ${file.name}. Текст извлечён; отправь сообщение, чтобы попросить MONO AI проанализировать его.')));
      }
    } catch (e) {
      showError('Ошибка обработки файла: $e');
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  Future<void> send() async {
    final prompt = controller.text.trim();
    if ((prompt.isEmpty && attachedName == null) || busy) return;
    controller.clear();
    final fullPrompt = attachedText != null && attachedText!.isNotEmpty
        ? '${prompt.isEmpty ? 'Проанализируй этот файл.' : prompt}\n\nСодержимое файла "$attachedName":\n$attachedText'
        : prompt;
    setState(() {
      messages.add(ChatMessage(prompt.isEmpty ? 'Проанализируй прикреплённый файл: $attachedName' : prompt, user: true));
      busy = true;
    });
    if (apiBaseUrl.isEmpty) {
      await Future.delayed(const Duration(milliseconds: 350));
      setState(() {
        messages.add(ChatMessage('Интерфейс готов. Чтобы включить настоящие ответы ИИ, разверни backend и укажи API_BASE_URL. Бесплатный режим использует Ollama, режим API — OpenAI-совместимый сервис.'));
        busy = false;
      });
      return;
    }
    try {
      final response = await http.post(
        Uri.parse('$apiBaseUrl/api/chat'),
        headers: {'Content-Type': 'application/json'},
        body: jsonEncode({'message': fullPrompt, 'provider': provider, 'mode': mode}),
      );
      final data = jsonDecode(response.body);
      if (response.statusCode >= 400) throw Exception(data['detail'] ?? response.body);
      setState(() => messages.add(ChatMessage(data['reply']?.toString() ?? 'Пустой ответ')));
      if (attachedText != null) setState(() { attachedText = null; attachedName = null; });
    } catch (e) {
      setState(() => messages.add(ChatMessage('Не удалось связаться с ИИ: $e')));
    } finally {
      setState(() => busy = false);
    }
  }

  Future<void> generate(String type) async {
    final prompt = controller.text.trim();
    if (prompt.isEmpty) { showError('Сначала напиши описание в поле ввода.'); return; }
    if (apiBaseUrl.isEmpty) { showError('Сначала разверни backend MONO AI и подключи API-провайдера.'); return; }
    setState(() { messages.add(ChatMessage('Запрос на генерацию ${type == 'image' ? 'изображения' : 'видео'}: $prompt', user: true)); busy = true; });
    try {
      final response = await http.post(Uri.parse('$apiBaseUrl/api/generate-$type'),
        headers: {'Content-Type': 'application/json'}, body: jsonEncode({'prompt': prompt}));
      final data = jsonDecode(response.body);
      if (response.statusCode >= 400) throw Exception(data['detail'] ?? response.body);
      setState(() => messages.add(ChatMessage(
        data['message']?.toString() ?? 'Готово',
        imageData: data['image_data_url']?.toString(),
        imageUrl: data['image_url']?.toString(),
        videoUrl: data['video_url']?.toString(),
      )));
    } catch (e) {
      setState(() => messages.add(ChatMessage('Не удалось выполнить генерацию: $e')));
    } finally {
      controller.clear();
      setState(() => busy = false);
    }
  }

  void showError(String text) {
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(text)));
  }

  Widget navItem(IconData icon, String label) {
    final selected = mode == label;
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 3),
      child: ListTile(
        dense: true, selected: selected, selectedTileColor: const Color(0xFF252831),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
        leading: Icon(icon, size: 20), title: Text(label, style: const TextStyle(fontSize: 13)),
        onTap: () => setState(() => mode = label),
      ),
    );
  }

  Widget messageContent(ChatMessage m) {
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      SelectableText(m.text, style: const TextStyle(height: 1.45)),
      if (m.imageData != null && m.imageData!.startsWith('data:image/'))
        Padding(padding: const EdgeInsets.only(top: 10), child: ClipRRect(
          borderRadius: BorderRadius.circular(12),
          child: Image.memory(base64Decode(m.imageData!.split(',').last), fit: BoxFit.contain),
        )),
      if (m.imageUrl != null)
        Padding(padding: const EdgeInsets.only(top: 8), child: SelectableText(m.imageUrl!, style: const TextStyle(color: Colors.lightBlueAccent))),
      if (m.videoUrl != null)
        Padding(padding: const EdgeInsets.only(top: 8), child: SelectableText('Видео: ${m.videoUrl}', style: const TextStyle(color: Colors.lightBlueAccent))),
    ]);
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: SafeArea(child: Row(children: [
        if (MediaQuery.sizeOf(context).width > 720)
          Container(
            width: 230, padding: const EdgeInsets.all(16),
            decoration: const BoxDecoration(border: Border(right: BorderSide(color: Color(0xFF24262D)))),
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              const Row(children: [Icon(Icons.blur_on, size: 28), SizedBox(width: 9), Text('MONO AI', style: TextStyle(fontWeight: FontWeight.w800, fontSize: 19, letterSpacing: 1.2))]),
              const SizedBox(height: 28),
              FilledButton.icon(onPressed: () => setState(() { messages.clear(); mode = 'Чат'; }), icon: const Icon(Icons.add), label: const Text('Новый чат')),
              const SizedBox(height: 22),
              const Text('ИНСТРУМЕНТЫ', style: TextStyle(fontSize: 10, color: Colors.white54, letterSpacing: 1.4)),
              const SizedBox(height: 8),
              navItem(Icons.chat_bubble_outline, 'Чат'), navItem(Icons.code, 'Разработка'),
              navItem(Icons.image_outlined, 'Изображения'), navItem(Icons.movie_outlined, 'Видео'), navItem(Icons.folder_open, 'Файлы'),
              const Spacer(), const Text('MONO AI • Preview 1.1', style: TextStyle(color: Colors.white38, fontSize: 11)),
            ]),
          ),
        Expanded(child: Column(children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(18, 14, 18, 12),
            child: Row(children: [
              if (MediaQuery.sizeOf(context).width <= 720) const Icon(Icons.blur_on, size: 25),
              if (MediaQuery.sizeOf(context).width <= 720) const SizedBox(width: 8),
              Text(mode, style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w700)),
              const Spacer(),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 10),
                decoration: BoxDecoration(color: const Color(0xFF17191F), borderRadius: BorderRadius.circular(12)),
                child: DropdownButtonHideUnderline(child: DropdownButton<String>(
                  value: provider, dropdownColor: const Color(0xFF20232B),
                  items: const [DropdownMenuItem(value: 'free', child: Text('Бесплатная модель')), DropdownMenuItem(value: 'api', child: Text('API-модель'))],
                  onChanged: (v) => setState(() => provider = v ?? 'free'),
                )),
              ),
            ]),
          ),
          if (MediaQuery.sizeOf(context).width <= 720)
            SingleChildScrollView(scrollDirection: Axis.horizontal, padding: const EdgeInsets.symmetric(horizontal: 12), child: Row(children: [
              for (final item in [('Чат', Icons.chat), ('Разработка', Icons.code), ('Изображения', Icons.image), ('Видео', Icons.movie), ('Файлы', Icons.folder)])
                Padding(padding: const EdgeInsets.only(right: 6), child: ChoiceChip(label: Text(item.$1), selected: mode == item.$1, onSelected: (_) => setState(() => mode = item.$1))),
            ])),
          Expanded(child: messages.isEmpty
            ? Center(child: Column(mainAxisSize: MainAxisSize.min, children: [
                const Icon(Icons.auto_awesome, size: 44, color: Colors.white70), const SizedBox(height: 14),
                const Text('Чем займёмся?', style: TextStyle(fontSize: 25, fontWeight: FontWeight.bold)),
                const SizedBox(height: 8), const Text('Напиши запрос или выбери инструмент', style: TextStyle(color: Colors.white54)),
              ]))
            : ListView.builder(controller: scroll, padding: const EdgeInsets.fromLTRB(18, 18, 18, 24), itemCount: messages.length + (busy ? 1 : 0), itemBuilder: (context, index) {
                if (index == messages.length) return const Padding(padding: EdgeInsets.all(16), child: Row(children: [SizedBox(width: 16, height: 16, child: CircularProgressIndicator(strokeWidth: 2)), SizedBox(width: 10), Text('MONO AI думает…', style: TextStyle(color: Colors.white60))]));
                final m = messages[index];
                return Align(alignment: m.user ? Alignment.centerRight : Alignment.centerLeft, child: Container(
                  constraints: const BoxConstraints(maxWidth: 760), margin: const EdgeInsets.only(bottom: 12), padding: const EdgeInsets.all(15),
                  decoration: BoxDecoration(color: m.user ? const Color(0xFF292D37) : const Color(0xFF17191F), borderRadius: BorderRadius.circular(18)),
                  child: messageContent(m),
                ));
              })),
          Padding(
            padding: const EdgeInsets.fromLTRB(14, 8, 14, 14),
            child: ConstrainedBox(constraints: const BoxConstraints(maxWidth: 850), child: Column(children: [
              if (attachedName != null) Align(alignment: Alignment.centerLeft, child: InputChip(label: Text(attachedName!), onDeleted: () => setState(() { attachedName = null; attachedText = null; }))),
              Row(children: [
                IconButton(tooltip: 'Прикрепить файл', onPressed: busy ? null : pickFile, icon: const Icon(Icons.attach_file)),
                Expanded(child: TextField(controller: controller, minLines: 1, maxLines: 5, onSubmitted: (_) => send(), decoration: const InputDecoration(hintText: 'Спроси что-нибудь у MONO AI…', contentPadding: EdgeInsets.symmetric(horizontal: 17, vertical: 14)))),
                const SizedBox(width: 8), IconButton.filled(onPressed: busy ? null : send, icon: const Icon(Icons.arrow_upward)),
              ]),
              const SizedBox(height: 8),
              Row(children: [
                TextButton.icon(onPressed: busy ? null : () => generate('image'), icon: const Icon(Icons.image_outlined, size: 17), label: const Text('Создать фото')),
                TextButton.icon(onPressed: busy ? null : () => generate('video'), icon: const Icon(Icons.movie_outlined, size: 17), label: const Text('Создать видео')),
                const Spacer(), const Text('Проверяй ответы ИИ', style: TextStyle(color: Colors.white38, fontSize: 10)),
              ]),
            ])),
          ),
        ])),
      ])),
    );
  }
}
