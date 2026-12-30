package kg.wora.wora_compose

import android.graphics.BitmapFactory
import android.graphics.BlurMaskFilter
import android.os.Bundle
import android.os.Handler
import android.os.HandlerThread
import android.os.Process
import android.os.SystemClock
import android.view.FrameMetrics
import android.view.WindowManager
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.Image
import androidx.compose.foundation.gestures.animateScrollBy
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.*
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.clipPath
import androidx.compose.ui.graphics.drawscope.drawIntoCanvas
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kg.wora.shared.CvSource
import kg.wora.shared.SensorSource
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.withContext
import java.io.File
import java.util.Collections
import kotlin.math.PI
import kotlin.math.cos
import kotlin.math.sin

object Log {
    val lines: MutableList<String> = Collections.synchronizedList(ArrayList())
    fun mark(name: String) { lines.add("MARK,$name,${System.nanoTime() / 1000}") }
}

class MainActivity : ComponentActivity() {
    private var sensors: SensorSource? = null
    private var cv: CvSource? = null
    private val metricsThread = HandlerThread("frame-metrics").apply { start() }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        window.addOnFrameMetricsAvailableListener({ _, m, _ ->
            val start = m.getMetric(FrameMetrics.INTENDED_VSYNC_TIMESTAMP)
            val total = m.getMetric(FrameMetrics.TOTAL_DURATION)
            val ui = m.getMetric(FrameMetrics.INPUT_HANDLING_DURATION) +
                m.getMetric(FrameMetrics.ANIMATION_DURATION) +
                m.getMetric(FrameMetrics.LAYOUT_MEASURE_DURATION) + m.getMetric(FrameMetrics.DRAW_DURATION)
            val render = m.getMetric(FrameMetrics.SYNC_DURATION) +
                m.getMetric(FrameMetrics.COMMAND_ISSUE_DURATION) + m.getMetric(FrameMetrics.SWAP_BUFFERS_DURATION)
            Log.lines.add("FRAME,${start / 1000},${(start + total) / 1000},${ui / 1000},${render / 1000}")
        }, Handler(metricsThread.looper))
        val workload = intent.getStringExtra("workload") ?: "A"
        val seconds = intent.getIntExtra("seconds", 30)
        Log.lines.add("INFO,mainTid,${Process.myTid()}")
        setContent {
            MaterialTheme {
                Surface(Modifier.fillMaxSize()) {
                    when (workload) {
                        "B" -> GraphicsPage(1)
                        "G" -> GraphicsPage(intent.getIntExtra("scale", 1))
                        "C" -> SensorPage()
                        else -> ListPage(seconds)
                    }
                }
            }
            LaunchedEffect(Unit) {
                withFrameNanos { }
                withFrameNanos { } // the first frame has been drawn by now
                reportFullyDrawn()
                Log.lines.add("INFO,fullyDrawnMs,${SystemClock.uptimeMillis() - Process.getStartUptimeMillis()}")
                Log.mark("start")
                delay(seconds * 1000L)
                Log.mark("end")
                delay(1500)
                if (workload == "C") {
                    Log.lines.add("COUNT,source,${sensors?.accelCount},${sensors?.gyroCount},${cv?.emitted}")
                    Log.lines.add("COUNT,ui,$uiAccel,$uiGyro,$uiCv")
                }
                val text = synchronized(Log.lines) { Log.lines.joinToString("\n") }
                withContext(Dispatchers.IO) {
                    val dir = getExternalFilesDir(null)!!
                    val tmp = File(dir, "result.tmp").apply { writeText(text) }
                    tmp.renameTo(File(dir, "result.csv"))
                }
            }
        }
    }

    override fun onDestroy() { sensors?.stop(); cv?.stop(); super.onDestroy() }

    // Workload C: sensors and simulated computer vision, delivered directly.
    private var uiAccel = 0
    private var uiGyro = 0
    private var uiCv = 0

    @Composable
    private fun SensorPage() {
        val accel = remember { ArrayDeque<Float>() }
        val gyro = remember { ArrayDeque<Float>() }
        val boxes = remember { arrayOf(DoubleArray(0)) }
        val revision = remember { mutableIntStateOf(0) }
        DisposableEffect(Unit) {
            sensors = SensorSource(this@MainActivity) { type, _, v ->
                val isAccel = type == 1
                if (isAccel) uiAccel++ else uiGyro++
                val q = if (isAccel) accel else gyro
                q.addLast(v[0])
                if (q.size > 200) q.removeFirst()
                revision.intValue++
            }.also { it.start() }
            cv = CvSource { boxes[0] = it; uiCv++; revision.intValue++ }.also { it.start() }
            onDispose { sensors?.stop(); cv?.stop() }
        }
        Canvas(Modifier.fillMaxSize()) {
            revision.intValue
            plot(accel, size.height * 0.15f, 6.dp.toPx(), Color(0xFFD32F2F))
            plot(gyro, size.height * 0.35f, 20.dp.toPx(), Color(0xFF1976D2))
            val b = boxes[0]
            val top = size.height * 0.5f
            var i = 1
            while (i + 5 < b.size) {
                drawRect(
                    Color(0xFF388E3C),
                    Offset(b[i].toFloat() * size.width, top + b[i + 1].toFloat() * top),
                    Size(b[i + 2].toFloat() * size.width, b[i + 3].toFloat() * top),
                    style = Stroke(2.dp.toPx()))
                i += 6
            }
        }
    }

    private fun DrawScope.plot(data: ArrayDeque<Float>, mid: Float, scale: Float, color: Color) {
        val path = Path()
        data.forEachIndexed { i, v ->
            val x = size.width * i / 199f
            val y = mid - v * scale
            if (i == 0) path.moveTo(x, y) else path.lineTo(x, y)
        }
        drawPath(path, color, style = Stroke(2.dp.toPx()))
    }
}

// Workload A: list scrolling.
private val imageCache = HashMap<Int, ImageBitmap>()

/** Decodes off the main thread and caches, as Flutter's Image.asset does. */
@Composable
private fun AssetImage(index: Int) {
    val assets = LocalContext.current.assets
    val bitmap by produceState(imageCache[index], index) {
        if (value == null) {
            value = withContext(Dispatchers.Default) {
                assets.open("img_%02d.png".format(index)).use { BitmapFactory.decodeStream(it) }.asImageBitmap()
            }.also { imageCache[index] = it }
        }
    }
    Box(Modifier.size(56.dp)) {
        bitmap?.let { Image(it, contentDescription = null, modifier = Modifier.fillMaxSize()) }
    }
}

@Composable
private fun ListPage(seconds: Int) {
    val state = rememberLazyListState()
    val density = LocalDensity.current
    LaunchedEffect(Unit) {
        withFrameNanos { }
        val stop = System.nanoTime() + (seconds + 1) * 1_000_000_000L
        val step = with(density) { 2400.dp.toPx() }
        val max = with(density) { (1000 * 72).dp.toPx() } - state.layoutInfo.viewportSize.height
        var position = 0f
        var direction = 1
        while (System.nanoTime() < stop) {
            if (position + direction * step > max || position + direction * step < 0) direction = -direction
            Log.mark("scroll_start")
            position += state.animateScrollBy(direction * step, tween(800, easing = LinearEasing))
            Log.mark("scroll_end")
            delay(200)
        }
    }
    LazyColumn(state = state, modifier = Modifier.fillMaxSize()) {
        items(1000) { i ->
            Row(
                Modifier.fillMaxWidth().height(72.dp).padding(horizontal = 16.dp, vertical = 8.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                AssetImage(i % 40)
                Spacer(Modifier.width(16.dp))
                Column(Modifier.weight(1f)) {
                    Text("Item $i", fontSize = 16.sp)
                    Text("Description of item $i", fontSize = 14.sp)
                }
                Canvas(Modifier.size(24.dp)) {
                    val path = Path()
                    for (k in 0 until 10) {
                        val r = (if (k % 2 == 0) 12.dp else 5.dp).toPx()
                        val a = -PI / 2 + k * PI / 5
                        val x = 12.dp.toPx() + r * cos(a).toFloat()
                        val y = 12.dp.toPx() + r * sin(a).toFloat()
                        if (k == 0) path.moveTo(x, y) else path.lineTo(x, y)
                    }
                    path.close()
                    drawPath(path, Color(0xFFFFB300))
                }
            }
        }
    }
}

// Workload B: complex graphics, redrawn every frame.
@Composable
private fun GraphicsPage(scale: Int) {
    val time = remember { mutableFloatStateOf(0f) }
    LaunchedEffect(Unit) {
        val start = withFrameNanos { it }
        while (true) withFrameNanos { time.floatValue = (it - start) / 1e9f }
    }
    Canvas(Modifier.fillMaxSize()) {
        val t = time.floatValue
        repeat(scale) { scene(t + it * 0.37f) }
    }
}

private fun DrawScope.scene(t: Float) {
    val w = size.width
    val h = size.height
    val d = density
    val ow = w * (0.9f + 0.08f * sin(t))
    val oh = h * (0.6f + 0.08f * cos(t))
    val oval = Path().apply { addOval(Rect(Offset(w / 2 - ow / 2, h * 0.4f - oh / 2), Size(ow, oh))) }
    clipPath(oval) {
        for (i in 0 until 12) {
            val cx = w * (0.5f + 0.35f * sin(t * 0.7f + i))
            val cy = h * (0.4f + 0.25f * cos(t * 0.6f + i * 1.3f))
            val path = Path()
            for (k in 0..8) {
                val a = k * PI.toFloat() / 4
                val r = (60 + 15 * sin(t * 2 + i + (k % 8))) * d
                val x = cx + r * cos(a)
                val y = cy + r * sin(a)
                if (k == 0) path.moveTo(x, y) else {
                    val m = a - PI.toFloat() / 8
                    path.quadraticTo(cx + 85 * d * cos(m), cy + 85 * d * sin(m), x, y)
                }
            }
            path.close()
            drawPath(path, Brush.linearGradient(
                listOf(Color.hsv(i * 30f, 0.8f, 1f, 0.8f), Color.hsv((i * 30f + 90) % 360, 0.8f, 1f, 0.8f)),
                Offset(cx - 60 * d, cy - 60 * d), Offset(cx + 60 * d, cy + 60 * d)))
        }
    }
    // Android converts radius to sigma as 0.57735 * radius + 0.5; invert it for sigma = 12 dp.
    val paint = Paint().apply {
        color = Color(0xFF3F51B5)
        asFrameworkPaint().maskFilter = BlurMaskFilter((12 * d - 0.5f) / 0.57735f, BlurMaskFilter.Blur.NORMAL)
    }
    drawIntoCanvas { c ->
        for (i in 0 until 6) {
            c.drawCircle(Offset(w * (0.1f + 0.16f * i), h * (0.78f + 0.03f * sin(t * 2 + i))), 24 * d, paint)
        }
    }
    val wave = Path()
    for (i in 0..300) {
        val x = w * i / 300
        val y = h * 0.9f + 30 * d * sin(i * 0.08f + t * 4)
        if (i == 0) wave.moveTo(x, y) else wave.lineTo(x, y)
    }
    drawPath(wave, Color(0xFFE91E63), style = Stroke(3 * d))
}
