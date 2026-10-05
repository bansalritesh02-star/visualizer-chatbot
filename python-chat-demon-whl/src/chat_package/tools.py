from langchain_core.tools import tool

@tool
def addition(first: int, second: int) -> str:
    """Add two numbers."""
    print("Addition tool called with:", first, second)
    return f"The sum of {first} and {second} is {first + second}."

@tool
def subtraction(first: int, second: int) -> str:
    """Subtract two numbers."""
    print("Subtraction tool called with:", first, second)
    return f"The difference between {first} and {second} is {first - second}."

@tool
def multiplication(first: int, second: int) -> str:
    """Multiply two numbers."""
    print("Multiplication tool called with:", first, second)
    return f"The product of {first} and {second} is {first * second}."

@tool
def division(first: int, second: int) -> str:
    """Divide two numbers."""
    if second == 0:
        return "Error: Division by zero is undefined."
    print("Division tool called with:", first, second)
    return f"The quotient of {first} and {second} is {first / second}."


