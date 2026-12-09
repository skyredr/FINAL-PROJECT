def serialize_seminar(seminar):
    registered_count = getattr(seminar, "registration_count", None)
    if registered_count is None:
        registered_count = seminar.registrations.count()

    return {
        "id": seminar.pk,
        "title": seminar.title,
        "description": seminar.description,
        "starts_at": seminar.starts_at.isoformat(),
        "ends_at": seminar.ends_at.isoformat(),
        "venue": seminar.venue,
        "capacity": seminar.capacity,
        "registered_count": registered_count,
        "seats_remaining": max(seminar.capacity - registered_count, 0),
    }
