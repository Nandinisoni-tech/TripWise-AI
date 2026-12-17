import math


def calculate_budget(budget_data, user_budget):

    if not math.isfinite(user_budget) or user_budget <= 0:
        raise ValueError("Total budget must be greater than zero.")

    categories = [
        "accommodation",
        "food",
        "local_transportation",
        "sightseeing_and_activities"
    ]

    for category in categories:

        if category not in budget_data:
            raise ValueError(f"Missing budget category: {category}")

        amount = budget_data[category]

        if (
            type(amount) not in (int, float)
            or not math.isfinite(amount)
            or amount < 0
        ):
            raise ValueError(f"Invalid expense for {category}")

    total_expenses = sum(budget_data[category] for category in categories)

    remaining_budget = user_budget - total_expenses

    budget_utilization = (total_expenses / user_budget) * 100

    if total_expenses <= user_budget:
        budget_status = "Within Budget"
    else:
        budget_status = "Over Budget"

    return {
        "total_budget": user_budget,
        "total_expenses": total_expenses,
        "remaining_budget": remaining_budget,
        "budget_utilization": round(budget_utilization, 2),
        "budget_status": budget_status
    }


def compare_budgets(original_summary, optimized_summary):

    original = original_summary["total_expenses"]
    optimized = optimized_summary["total_expenses"]

    savings = original - optimized

    savings_percentage = (savings / original) * 100 if original > 0 else 0.0

    return {
        "savings": savings,
        "savings_percentage": round(savings_percentage, 2)
    }


if __name__ == "__main__":

    sample_budget = {
        "accommodation": 4500,
        "food": 3500,
        "local_transportation": 3000,
        "sightseeing_and_activities": 2500
    }

    result = calculate_budget(sample_budget, 15000)

    for key, value in result.items():
        print(f"{key}: {value}")