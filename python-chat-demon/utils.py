def calculate_average(numbers):
    if not numbers:
        raise ValueError("Cannot calculate average of an empty list")
    total = 0
    for num in numbers:
        total += num
    return total / len(numbers)


def get_user_name(user):
    if user is None:
        raise ValueError("User cannot be None")
    name = user.get("name")
    if name is None:
        raise KeyError("User is missing a 'name' field")
    return name.upper()