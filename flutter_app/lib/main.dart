import 'dart:async';
import 'dart:collection';
import 'dart:developer' show Timeline;
import 'dart:ffi' hide Size;
import 'dart:ffi' as ffi show Size;
import 'dart:io';
import 'dart:math';
import 'dart:typed_data';
import 'dart:ui' as ui;

import 'package:flutter/material.dart';
import 'package:flutter/scheduler.dart';
import 'package:flutter/services.dart';

const control = MethodChannel('wora/control');
final log = <String>[];

/// Microseconds on CLOCK_MONOTONIC, the clock SurfaceFlinger also uses.
int nowUs() => Timeline.now;
void mark(String name) => log.add('MARK,$name,${nowUs()}');

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  final cfg = (await control.invokeMapMethod<String, dynamic>('config'))!;
  final gettid = DynamicLibrary.process()
      .lookupFunction<Int32 Function(), int Function()>('gettid');
  log.add('INFO,mainTid,${cfg['mainTid']}');
  log.add('INFO,dartTid,${gettid()}');
  SchedulerBinding.instance.addTimingsCallback((timings) {
    for (final t in timings) {
      log.add('FRAME,${t.timestampInMicroseconds(ui.FramePhase.vsyncStart)},'
          '${t.timestampInMicroseconds(ui.FramePhase.rasterFinish)},'
          '${t.buildDuration.inMicroseconds},${t.rasterDuration.inMicroseconds}');
    }
  });
  final seconds = cfg['seconds'] as int;
  runApp(MaterialApp(
    debugShowCheckedModeBanner: false,
    home: Scaffold(
      body: switch (cfg['workload']) {
        'B' => const GraphicsPage(),
        'G' => GraphicsPage(scale: cfg['scale'] as int),
        'C' => const SensorPage(),
        'E' => const SensorPage(vision: false),
        'F' => const SensorPage(vision: false, ffi: true),
        'D' => const Center(child: Text('Interop')),
        _ => ListPage(seconds: seconds),
      },
    ),
  ));
  await WidgetsBinding.instance.waitUntilFirstFrameRasterized;
  log.add('INFO,fullyDrawnMs,${await control.invokeMethod<int>('fullyDrawn')}');
  mark('start');
  if (cfg['workload'] == 'D') {
    await runInterop();
  } else {
    await Future<void>.delayed(Duration(seconds: seconds));
  }
  mark('end');
  await Future<void>.delayed(const Duration(milliseconds: 1500));
  if ('CE'.contains(cfg['workload'] as String)) {
    final s = (await control.invokeMapMethod<String, dynamic>('stats'))!;
    log.add('COUNT,source,${s['accel']},${s['gyro']},${s['cv']}');
    log.add('COUNT,ui,${SensorPage.accel},${SensorPage.gyro},${SensorPage.cv}');
    log.add('RTT_NS,${(s['roundTrips'] as List).join(',')}');
  }
  if (cfg['workload'] == 'F') {
    log.add('COUNT,source,${NdkSensors.count(0)},${NdkSensors.count(1)},0');
    log.add('COUNT,ui,${SensorPage.accel},${SensorPage.gyro},0');
  }
  final tmp = File('${cfg['dir']}/result.tmp');
  await tmp.writeAsString(log.join('\n'), flush: true);
  await tmp.rename('${cfg['dir']}/result.csv');
}

// Workload A: list scrolling.
class ListPage extends StatefulWidget {
  const ListPage({super.key, required this.seconds});
  final int seconds;
  @override
  State<ListPage> createState() => _ListPageState();
}

class _ListPageState extends State<ListPage> {
  final scroll = ScrollController();

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => run());
  }

  Future<void> run() async {
    final stop = nowUs() + (widget.seconds + 1) * 1000000;
    var direction = 1;
    while (mounted && nowUs() < stop) {
      final p = scroll.position;
      if (p.pixels + direction * 2400 > p.maxScrollExtent ||
          p.pixels + direction * 2400 < 0) {
        direction = -direction;
      }
      mark('scroll_start');
      await scroll.animateTo(p.pixels + direction * 2400,
          duration: const Duration(milliseconds: 800), curve: Curves.linear);
      mark('scroll_end');
      await Future<void>.delayed(const Duration(milliseconds: 200));
    }
  }

  @override
  Widget build(BuildContext context) => ListView.builder(
        controller: scroll,
        itemCount: 1000,
        itemExtent: 72,
        itemBuilder: (_, i) => Padding(
          padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
          child: Row(children: [
            Image.asset('assets/images/img_${(i % 40).toString().padLeft(2, '0')}.png',
                width: 56, height: 56),
            const SizedBox(width: 16),
            Expanded(
              child: Column(
                mainAxisAlignment: MainAxisAlignment.center,
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text('Item $i', style: const TextStyle(fontSize: 16)),
                  Text('Description of item $i', style: const TextStyle(fontSize: 14)),
                ],
              ),
            ),
            const CustomPaint(size: Size(24, 24), painter: StarPainter()),
          ]),
        ),
      );
}

class StarPainter extends CustomPainter {
  const StarPainter();
  @override
  void paint(Canvas canvas, Size size) {
    final path = Path();
    for (var i = 0; i < 10; i++) {
      final r = i.isEven ? 12.0 : 5.0;
      final a = -pi / 2 + i * pi / 5;
      final x = 12 + r * cos(a), y = 12 + r * sin(a);
      i == 0 ? path.moveTo(x, y) : path.lineTo(x, y);
    }
    canvas.drawPath(path..close(), Paint()..color = const Color(0xFFFFB300));
  }

  @override
  bool shouldRepaint(StarPainter oldDelegate) => false;
}

// Workload B: complex graphics, redrawn every frame.
class GraphicsPage extends StatefulWidget {
  const GraphicsPage({super.key, this.scale = 1});

  /// How many times the scene is drawn per frame (workload G uses more than one).
  final int scale;
  @override
  State<GraphicsPage> createState() => _GraphicsPageState();
}

class _GraphicsPageState extends State<GraphicsPage> with SingleTickerProviderStateMixin {
  final time = ValueNotifier<double>(0);
  late final Ticker ticker;
  @override
  void initState() {
    super.initState();
    ticker = createTicker((e) => time.value = e.inMicroseconds / 1e6)..start();
  }

  @override
  void dispose() {
    ticker.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) =>
      CustomPaint(size: Size.infinite, painter: ScenePainter(time, widget.scale));
}

class ScenePainter extends CustomPainter {
  ScenePainter(this.time, this.scale) : super(repaint: time);
  final int scale;
  final ValueNotifier<double> time;

  @override
  void paint(Canvas canvas, Size size) {
    for (var i = 0; i < scale; i++) {
      scene(canvas, size, time.value + i * 0.37);
    }
  }

  void scene(Canvas canvas, Size size, double t) {
    final w = size.width, h = size.height;
    canvas.save();
    canvas.clipPath(Path()
      ..addOval(Rect.fromCenter(
          center: Offset(w / 2, h * 0.4),
          width: w * (0.9 + 0.08 * sin(t)),
          height: h * (0.6 + 0.08 * cos(t)))));
    for (var i = 0; i < 12; i++) {
      final cx = w * (0.5 + 0.35 * sin(t * 0.7 + i));
      final cy = h * (0.4 + 0.25 * cos(t * 0.6 + i * 1.3));
      final path = Path();
      for (var k = 0; k <= 8; k++) {
        final a = k * pi / 4, r = 60 + 15 * sin(t * 2 + i + (k % 8));
        final x = cx + r * cos(a), y = cy + r * sin(a);
        if (k == 0) {
          path.moveTo(x, y);
        } else {
          final m = a - pi / 8;
          path.quadraticBezierTo(cx + 85 * cos(m), cy + 85 * sin(m), x, y);
        }
      }
      canvas.drawPath(
          path..close(),
          Paint()
            ..isAntiAlias = true
            ..shader = ui.Gradient.linear(Offset(cx - 60, cy - 60), Offset(cx + 60, cy + 60), [
              HSVColor.fromAHSV(0.8, i * 30.0, 0.8, 1).toColor(),
              HSVColor.fromAHSV(0.8, (i * 30.0 + 90) % 360, 0.8, 1).toColor(),
            ]));
    }
    canvas.restore();
    for (var i = 0; i < 6; i++) {
      canvas.drawCircle(
          Offset(w * (0.1 + 0.16 * i), h * (0.78 + 0.03 * sin(t * 2 + i))),
          24,
          Paint()
            ..color = const Color(0xFF3F51B5)
            ..maskFilter = const MaskFilter.blur(BlurStyle.normal, 12));
    }
    final wave = Path();
    for (var i = 0; i <= 300; i++) {
      final x = w * i / 300, y = h * 0.9 + 30 * sin(i * 0.08 + t * 4);
      i == 0 ? wave.moveTo(x, y) : wave.lineTo(x, y);
    }
    canvas.drawPath(
        wave,
        Paint()
          ..style = PaintingStyle.stroke
          ..strokeWidth = 3
          ..color = const Color(0xFFE91E63));
  }

  @override
  bool shouldRepaint(ScenePainter oldDelegate) => false;
}

// Workload C: sensors and simulated computer vision through EventChannels.
class SensorPage extends StatefulWidget {
  const SensorPage({super.key, this.vision = true, this.ffi = false});

  /// C: channels and vision. E: sensors by channel. F: sensors by NDK and FFI.
  final bool vision, ffi;
  static int accel = 0, gyro = 0, cv = 0;
  @override
  State<SensorPage> createState() => _SensorPageState();
}

class _SensorPageState extends State<SensorPage> {
  final accel = ListQueue<double>(), gyro = ListQueue<double>();
  final revision = ValueNotifier<int>(0);
  final subs = <StreamSubscription<dynamic>>[];
  List<double> boxes = const [];
  Ticker? ticker;

  void add(bool isAccel, double value) {
    isAccel ? SensorPage.accel++ : SensorPage.gyro++;
    final q = isAccel ? accel : gyro;
    q.addLast(value);
    if (q.length > 200) q.removeFirst();
  }

  @override
  void initState() {
    super.initState();
    if (widget.ffi) {
      log.add('INFO,ndkSensors,${NdkSensors.start()}');
      ticker = Ticker((_) {
        final n = NdkSensors.drain(NdkSensors.buffer, 512);
        for (var i = 0; i < n; i++) {
          add(NdkSensors.buffer[i * 2] == 1, NdkSensors.buffer[i * 2 + 1]);
        }
        if (n > 0) revision.value++;
      })..start();
    } else {
      subs.add(const EventChannel('wora/sensors').receiveBroadcastStream().listen((e) {
        final v = e as List;
        add(v[0] == 1, v[2] as double);
        revision.value++;
      }));
    }
    if (!widget.vision) return;
    subs.add(const EventChannel('wora/cv').receiveBroadcastStream().listen((e) {
      boxes = e as List<double>;
      SensorPage.cv++;
      revision.value++;
      control.invokeMethod<void>('ack', boxes[0].toInt());
    }));
  }

  @override
  void dispose() {
    ticker?.dispose();
    for (final s in subs) {
      s.cancel();
    }
    super.dispose();
  }

  @override
  Widget build(BuildContext context) =>
      CustomPaint(size: Size.infinite, painter: SensorPainter(this));
}

/// Bindings to sensors.c.
abstract final class NdkSensors {
  static final _lib = DynamicLibrary.open('libwora_sensors.so');
  static final start = _lib.lookupFunction<Int32 Function(), int Function()>('wora_start');
  static final drain = _lib.lookupFunction<Int32 Function(Pointer<Double>, Int32),
      int Function(Pointer<Double>, int)>('wora_drain');
  static final count =
      _lib.lookupFunction<Int32 Function(Int32), int Function(int)>('wora_count');
  static final buffer = DynamicLibrary.process()
      .lookupFunction<Pointer<Double> Function(ffi.Size), Pointer<Double> Function(int)>(
          'malloc')(512 * 2 * 8);
}

class SensorPainter extends CustomPainter {
  SensorPainter(this.s) : super(repaint: s.revision);
  final _SensorPageState s;

  void plot(Canvas c, Size size, Iterable<double> data, double mid, double scale, Color color) {
    final path = Path();
    var i = 0;
    for (final v in data) {
      final x = size.width * i / 199, y = mid - v * scale;
      i++ == 0 ? path.moveTo(x, y) : path.lineTo(x, y);
    }
    c.drawPath(
        path,
        Paint()
          ..style = PaintingStyle.stroke
          ..strokeWidth = 2
          ..color = color);
  }

  @override
  void paint(Canvas canvas, Size size) {
    plot(canvas, size, s.accel, size.height * 0.15, 6, const Color(0xFFD32F2F));
    plot(canvas, size, s.gyro, size.height * 0.35, 20, const Color(0xFF1976D2));
    final p = Paint()
      ..style = PaintingStyle.stroke
      ..strokeWidth = 2
      ..color = const Color(0xFF388E3C);
    final top = size.height * 0.5, h = size.height * 0.5;
    for (var i = 1; i + 5 < s.boxes.length; i += 6) {
      canvas.drawRect(
          Rect.fromLTWH(s.boxes[i] * size.width, top + s.boxes[i + 1] * h,
              s.boxes[i + 2] * size.width, s.boxes[i + 3] * h),
          p);
    }
  }

  @override
  bool shouldRepaint(SensorPainter oldDelegate) => false;
}

// Workload D: per-call cost of crossing the Dart-native boundary.
Future<void> runInterop() async {
  final payloads = <String, (Object, int)>{
    'int': (1, 3000),
    'cv121': (Float64List(121), 3000),
    'bytes64k': (Uint8List(65536), 1000),
  };
  for (final MapEntry(key: name, value: (payload, calls)) in payloads.entries) {
    for (var i = 0; i < 300; i++) {
      await control.invokeMethod<Object>('echo', payload);
    }
    final samples = <int>[];
    final sw = Stopwatch()..start();
    for (var i = 0; i < calls; i++) {
      final t = sw.elapsedTicks;
      await control.invokeMethod<Object>('echo', payload);
      samples.add((sw.elapsedTicks - t) * 1000000000 ~/ sw.frequency);
    }
    log.add('CHANNEL_NS,$name,${samples.join(',')}');
  }
  final getpid = DynamicLibrary.process()
      .lookupFunction<Int32 Function(), int Function()>('getpid');
  final batches = <double>[];
  var sink = 0;
  for (var b = 0; b < 25; b++) {
    final sw = Stopwatch()..start();
    for (var i = 0; i < 100000; i++) {
      sink ^= getpid();
    }
    final ns = sw.elapsedTicks * 1e9 / sw.frequency / 100000;
    if (b >= 5) batches.add(ns);
  }
  log.add('FFI_NS,getpid,${batches.join(',')}');
  log.add('INFO,sink,$sink');
}
