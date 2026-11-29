#ifndef SMART_CAMPUS_GHOST_DETECTOR_H
#define SMART_CAMPUS_GHOST_DETECTOR_H

#include <stdbool.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

typedef enum {
    GD_UNKNOWN = 0,
    GD_PRESENT,
    GD_ABSENT
} gd_presence_t;

typedef struct {
    uint64_t booking_key;
    uint64_t empty_ms;
} gd_event_t;

typedef struct {
    uint64_t threshold_ms;
    uint64_t max_gap_ms;
    uint64_t booking_key;
    uint64_t last_seen_ms;
    uint64_t absent_since_ms;
    bool have_sample;
    bool absent_window;
    bool emitted;
} gd_state_t;

/* Returns false for a null state or a zero threshold/gap. */
bool gd_init(gd_state_t *state, uint64_t threshold_ms, uint64_t max_gap_ms);

/* Call even without a sample. booking_key == 0 means no valid booking. */
void gd_tick(gd_state_t *state, uint64_t now_ms, uint64_t booking_key);

/*
 * Call only for a new observation, on the same monotonic clock as gd_tick.
 * Process observations in capture order, before a later tick for the same
 * iteration. On true, *event contains a single new detector event.
 */
bool gd_observe(gd_state_t *state, uint64_t observed_ms,
                uint64_t booking_key, gd_presence_t presence,
                gd_event_t *event);

#ifdef __cplusplus
}
#endif

#endif
