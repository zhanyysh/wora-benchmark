// NDK sensor access for Dart FFI. wora_start must be called on a thread with a looper.
// With merged threads that is the main thread, so no locking is needed.
#include <android/looper.h>
#include <android/sensor.h>
#include <stddef.h>

#define CAP 4096
static double ring[CAP][2];
static unsigned head, tail;
static int counts[2];
static ASensorEventQueue *queue;

static int on_events(int fd, int events, void *data) {
  ASensorEvent e[16];
  ssize_t n;
  while ((n = ASensorEventQueue_getEvents(queue, e, 16)) > 0) {
    for (ssize_t i = 0; i < n; i++) {
      counts[e[i].type == ASENSOR_TYPE_ACCELEROMETER ? 0 : 1]++;
      ring[head % CAP][0] = e[i].type;
      ring[head % CAP][1] = e[i].data[0];
      head++;
    }
  }
  return 1;
}

int wora_start(void) {
  ALooper *looper = ALooper_forThread();
  if (!looper) return -1;
  ASensorManager *m = ASensorManager_getInstance();
  queue = ASensorManager_createEventQueue(m, looper, ALOOPER_POLL_CALLBACK, on_events, NULL);
  const int types[2] = {ASENSOR_TYPE_ACCELEROMETER, ASENSOR_TYPE_GYROSCOPE};
  int enabled = 0;
  for (int i = 0; i < 2; i++) {
    const ASensor *s = ASensorManager_getDefaultSensor(m, types[i]);
    if (s && ASensorEventQueue_enableSensor(queue, s) == 0) {
      ASensorEventQueue_setEventRate(queue, s, 5000);
      enabled++;
    }
  }
  return enabled;
}

// Copies pending (type, x) pairs to out and returns how many were copied.
int wora_drain(double *out, int max) {
  int n = 0;
  if (head - tail > CAP) tail = head - CAP;
  while (tail != head && n < max) {
    out[n * 2] = ring[tail % CAP][0];
    out[n * 2 + 1] = ring[tail % CAP][1];
    tail++;
    n++;
  }
  return n;
}

int wora_count(int i) { return counts[i]; }
