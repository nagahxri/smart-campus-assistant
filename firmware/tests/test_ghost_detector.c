#include "ghost_detector.h"

#include <assert.h>
#include <stdio.h>

static void absent_range(gd_state_t *state, uint64_t booking,
                         uint64_t start, uint64_t end)
{
    gd_event_t event;
    for (uint64_t ms = start; ms <= end; ms += 1000) {
        assert(!gd_observe(state, ms, booking, GD_ABSENT, &event));
    }
}

static void expect_event(gd_state_t *state, uint64_t now,
                         uint64_t booking, uint64_t expected_empty)
{
    gd_event_t event;
    assert(gd_observe(state, now, booking, GD_ABSENT, &event));
    assert(event.booking_key == booking);
    assert(event.empty_ms == expected_empty);
}

static void test_threshold(uint64_t threshold)
{
    gd_state_t state;
    gd_event_t event;
    assert(gd_init(&state, threshold, 1500));

    absent_range(&state, 42, 0, threshold - 1000);
    assert(!gd_observe(&state, threshold - 1, 42, GD_ABSENT, &event));
    expect_event(&state, threshold, 42, threshold);

    assert(!gd_observe(&state, threshold + 1000, 42, GD_ABSENT, &event));
}

static void test_reset_by_presence(gd_presence_t signal)
{
    gd_state_t state;
    gd_event_t event;
    assert(gd_init(&state, 30000, 1500));

    absent_range(&state, 42, 0, 19000);
    assert(!gd_observe(&state, 20000, 42, signal, &event));

    absent_range(&state, 42, 21000, 50000);
    expect_event(&state, 51000, 42, 30000);
}

static void test_camera_silence(void)
{
    gd_state_t state;
    assert(gd_init(&state, 30000, 1500));

    absent_range(&state, 42, 0, 20000);
    gd_tick(&state, 21500, 42);
    assert(state.absent_window);
    gd_tick(&state, 21501, 42);
    assert(!state.absent_window);
    gd_tick(&state, 30000, 42);
    assert(!state.emitted);

    absent_range(&state, 42, 31000, 60000);
    expect_event(&state, 61000, 42, 30000);
}

static void test_gap_without_tick(void)
{
    gd_state_t state;
    assert(gd_init(&state, 30000, 1500));

    absent_range(&state, 42, 0, 20000);
    absent_range(&state, 42, 30000, 59000);
    expect_event(&state, 60000, 42, 30000);
}

static void test_booking_switch_and_expiry(void)
{
    gd_state_t state;
    gd_event_t event;
    assert(gd_init(&state, 30000, 1500));

    absent_range(&state, 42, 0, 20000);
    absent_range(&state, 43, 21000, 50000);
    expect_event(&state, 51000, 43, 30000);

    gd_tick(&state, 52000, 0);
    assert(!state.absent_window);
    assert(!gd_observe(&state, 53000, 0, GD_ABSENT, &event));

    absent_range(&state, 44, 54000, 83000);
    expect_event(&state, 84000, 44, 30000);
}

static void test_duplicate_observation(void)
{
    gd_state_t state;
    gd_event_t event;
    assert(gd_init(&state, 30000, 1500));

    absent_range(&state, 42, 0, 1000);
    assert(!gd_observe(&state, 1000, 42, GD_ABSENT, &event));
    assert(!gd_observe(&state, 999, 42, GD_ABSENT, &event));
    gd_tick(&state, 2501, 42);
    assert(!state.absent_window);

    absent_range(&state, 42, 3000, 32000);
    expect_event(&state, 33000, 42, 30000);
}

int main(void)
{
    test_threshold(30000);
    test_threshold(1800000);
    test_reset_by_presence(GD_PRESENT);
    test_reset_by_presence(GD_UNKNOWN);
    test_camera_silence();
    test_gap_without_tick();
    test_booking_switch_and_expiry();
    test_duplicate_observation();

    puts("PASS: ghost detector host tests");
    return 0;
}
