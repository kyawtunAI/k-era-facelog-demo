from datetime import date, timedelta

from attendance import check_in_status
from sample_data import SAMPLE_PEOPLE, plan_day

MONDAY = date(2026, 12, 14)


def test_twelve_people_with_unique_names():
    names = [p.full_name for p in SAMPLE_PEOPLE]
    assert len(names) == 12
    assert len(set(names)) == 12


def test_plan_is_deterministic():
    person = SAMPLE_PEOPLE[0]
    assert plan_day(person, MONDAY) == plan_day(person, MONDAY)


def test_no_work_on_weekends():
    saturday, sunday = MONDAY + timedelta(days=5), MONDAY + timedelta(days=6)
    for person in SAMPLE_PEOPLE:
        assert plan_day(person, saturday).check_in is None
        assert plan_day(person, sunday).check_in is None


def test_times_are_realistic_and_ordered():
    for person in SAMPLE_PEOPLE:
        for offset in range(30):
            day = MONDAY + timedelta(days=offset)
            plan = plan_day(person, day)
            if plan.check_in is None:
                continue
            assert plan.check_in.date() == day
            assert 8 <= plan.check_in.hour <= 9
            if plan.check_out is not None:
                assert plan.check_out > plan.check_in
                assert 17 <= plan.check_out.hour <= 18


def test_mix_of_on_time_and_late():
    statuses = [
        check_in_status(plan.check_in)
        for person in SAMPLE_PEOPLE
        for offset in range(20)
        if (plan := plan_day(person, MONDAY + timedelta(days=offset))).check_in
    ]
    late_share = statuses.count("late") / len(statuses)
    assert 0.05 < late_share < 0.4
