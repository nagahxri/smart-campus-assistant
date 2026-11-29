#include "ghost_detector.h"

#include <stddef.h>

bool gd_init(gd_state_t *state, uint64_t threshold_ms, uint64_t max_gap_ms)
{
    if (state == NULL || threshold_ms == 0 || max_gap_ms == 0) {
        return false;
    }

    *state = (gd_state_t){
        .threshold_ms = threshold_ms,
        .max_gap_ms = max_gap_ms,
    };
    return true;
}

static void clear_observation(gd_state_t *state)
{
    state->have_sample = false;
    state->absent_window = false;
}

static void select_booking(gd_state_t *state, uint64_t booking_key)
{
    if (state->booking_key != booking_key) {
        clear_observation(state);
        state->emitted = false;
        state->booking_key = booking_key;
    }
}

void gd_tick(gd_state_t *state, uint64_t now_ms, uint64_t booking_key)
{
    select_booking(state, booking_key);

    if (state->have_sample &&
        (now_ms < state->last_seen_ms ||
         now_ms - state->last_seen_ms > state->max_gap_ms)) {
        clear_observation(state);
    }
}

bool gd_observe(gd_state_t *state, uint64_t observed_ms,
                uint64_t booking_key, gd_presence_t presence,
                gd_event_t *event)
{
    select_booking(state, booking_key);
    if (booking_key == 0) {
        return false;
    }

    if (state->have_sample && observed_ms <= state->last_seen_ms) {
        /* A non-new sample cannot extend the window. Fail closed if
           the conflicting sample reports present or unknown. */
        if (presence != GD_ABSENT) {
            state->absent_window = false;
        }
        return false;
    }

    gd_tick(state, observed_ms, booking_key);
    state->last_seen_ms = observed_ms;
    state->have_sample = true;

    if (presence != GD_ABSENT) {
        state->absent_window = false;
        return false;
    }

    if (!state->absent_window) {
        state->absent_window = true;
        state->absent_since_ms = observed_ms;
    }

    const uint64_t empty_ms = observed_ms - state->absent_since_ms;
    if (state->emitted || empty_ms < state->threshold_ms || event == NULL) {
        return false;
    }

    *event = (gd_event_t){
        .booking_key = booking_key,
        .empty_ms = empty_ms,
    };
    state->emitted = true;
    return true;
}
