def risk_level(pm25: float) -> str:
    if pm25 <= 15:
        return "good"
    if pm25 <= 25:
        return "moderate"
    if pm25 <= 37.5:
        return "unhealthy-sensitive"
    if pm25 <= 75:
        return "unhealthy"
    return "very-unhealthy"
