package kg.wora.shared

import android.content.Context
import android.hardware.Sensor
import android.hardware.SensorEvent
import android.hardware.SensorEventListener
import android.hardware.SensorManager
import android.os.Handler
import android.os.HandlerThread
import android.os.Looper
import android.os.SystemClock
import java.util.concurrent.atomic.AtomicInteger
import kotlin.math.sin

/** Accelerometer and gyroscope at a requested 200 Hz, delivered on the main thread. */
class SensorSource(context: Context, private val onSample: (Int, Long, FloatArray) -> Unit) :
    SensorEventListener {
    private val manager = context.getSystemService(Context.SENSOR_SERVICE) as SensorManager
    var accelCount = 0; private set
    var gyroCount = 0; private set

    fun start() {
        val main = Handler(Looper.getMainLooper())
        for (type in intArrayOf(Sensor.TYPE_ACCELEROMETER, Sensor.TYPE_GYROSCOPE)) {
            manager.getDefaultSensor(type)?.let { manager.registerListener(this, it, 5_000, main) }
        }
    }

    fun stop() = manager.unregisterListener(this)

    override fun onSensorChanged(e: SensorEvent) {
        if (e.sensor.type == Sensor.TYPE_ACCELEROMETER) accelCount++ else gyroCount++
        onSample(e.sensor.type, e.timestamp, e.values)
    }

    override fun onAccuracyChanged(sensor: Sensor?, accuracy: Int) = Unit
}

/**
 * Simulated computer vision: 20 boxes every 33 ms, 121 numbers per result.
 * It runs on its own thread against absolute deadlines, so a busy UI cannot slow the
 * source and lateness does not accumulate. Results are posted to the main thread.
 */
class CvSource(private val onResult: (DoubleArray) -> Unit) {
    private val thread = HandlerThread("cv-source")
    private val main = Handler(Looper.getMainLooper())
    private val counter = AtomicInteger()
    @Volatile private var running = false
    val emitted: Int get() = counter.get()

    fun start() {
        running = true
        thread.start()
        val handler = Handler(thread.looper)
        val base = SystemClock.uptimeMillis()
        lateinit var tick: Runnable
        tick = Runnable {
            if (running) {
                val id = counter.incrementAndGet()
                val result = make(id)
                main.post { if (running) onResult(result) }
                handler.postAtTime(tick, base + id * PERIOD_MS)
            }
        }
        handler.post(tick)
    }

    fun stop() { running = false; thread.quitSafely() }

    private fun make(id: Int) = DoubleArray(121).also { a ->
        a[0] = id.toDouble()
        for (i in 0 until 20) {
            val p = 1 + i * 6
            a[p] = 0.45 + 0.4 * sin(id * 0.05 + i)
            a[p + 1] = 0.45 + 0.4 * sin(id * 0.04 + i * 1.7)
            a[p + 2] = 0.10
            a[p + 3] = 0.08
            a[p + 4] = (i % 5).toDouble()
            a[p + 5] = 0.5 + 0.02 * i
        }
    }

    companion object { const val PERIOD_MS = 33L }
}
