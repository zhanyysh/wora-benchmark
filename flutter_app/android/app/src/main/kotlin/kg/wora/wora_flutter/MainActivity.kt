package kg.wora.wora_flutter

import android.os.Process
import android.os.SystemClock
import android.view.WindowManager
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.EventChannel
import io.flutter.plugin.common.MethodChannel
import kg.wora.shared.CvSource
import kg.wora.shared.SensorSource

class MainActivity : FlutterActivity() {
    private var sensors: SensorSource? = null
    private var cv: CvSource? = null
    private val sentAt = HashMap<Int, Long>()
    private val roundTrips = ArrayList<Long>()

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        val messenger = flutterEngine.dartExecutor.binaryMessenger
        MethodChannel(messenger, "wora/control").setMethodCallHandler { call, result ->
            when (call.method) {
                "config" -> result.success(mapOf(
                    "workload" to (intent.getStringExtra("workload") ?: "A"),
                    "seconds" to intent.getIntExtra("seconds", 30),
                    "scale" to intent.getIntExtra("scale", 1),
                    "dir" to getExternalFilesDir(null)!!.absolutePath,
                    "mainTid" to Process.myTid()))
                "echo" -> result.success(call.arguments)
                "ack" -> {
                    sentAt.remove(call.arguments as Int)?.let { roundTrips.add(System.nanoTime() - it) }
                    result.success(null)
                }
                "stats" -> result.success(mapOf(
                    "accel" to (sensors?.accelCount ?: 0),
                    "gyro" to (sensors?.gyroCount ?: 0),
                    "cv" to (cv?.emitted ?: 0),
                    "roundTrips" to roundTrips.toLongArray()))
                "fullyDrawn" -> {
                    reportFullyDrawn()
                    result.success(SystemClock.uptimeMillis() - Process.getStartUptimeMillis())
                }
                else -> result.notImplemented()
            }
        }
        EventChannel(messenger, "wora/sensors").setStreamHandler(object : EventChannel.StreamHandler {
            override fun onListen(arguments: Any?, sink: EventChannel.EventSink) {
                sensors = SensorSource(this@MainActivity) { type, t, v ->
                    sink.success(listOf(type, t, v[0].toDouble(), v[1].toDouble(), v[2].toDouble()))
                }.also { it.start() }
            }
            override fun onCancel(arguments: Any?) { sensors?.stop() }
        })
        EventChannel(messenger, "wora/cv").setStreamHandler(object : EventChannel.StreamHandler {
            override fun onListen(arguments: Any?, sink: EventChannel.EventSink) {
                cv = CvSource { r -> sentAt[r[0].toInt()] = System.nanoTime(); sink.success(r) }
                    .also { it.start() }
            }
            override fun onCancel(arguments: Any?) { cv?.stop() }
        })
    }

    override fun onDestroy() { sensors?.stop(); cv?.stop(); super.onDestroy() }
}
