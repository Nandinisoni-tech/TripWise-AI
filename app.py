
import streamlit as st
import plotly.express as px
import base64
import logging
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from html import escape
from urllib.parse import urlparse, unquote, quote
from llm_service import (
    generate_travel_plan,
    optimize_travel_plan,
    get_attraction_image
)
from budget import calculate_budget, compare_budgets
from pdf_generator import generate_pdf
from streamlit_folium import st_folium
from map_service import (
    GeocodingUnavailable,
    build_map,
    build_stops,
    day_color,
    day_legs
)

logger = logging.getLogger("travel_planner")

st.set_page_config(
    page_title="AI Travel Planner",
    page_icon="✈️",
    layout="wide"
)


# Load CSS

css_path = Path(__file__).parent / "style.css"

if css_path.exists():
    st.html(css_path)


# UI Helpers

def section_header(eyebrow, title, subtitle=""):

    sub = f'<p class="sec-sub">{escape(subtitle)}</p>' if subtitle else ""

    st.html(
        f'<div class="sec"><span class="sec-eyebrow">{escape(eyebrow)}</span>'
        f'<h2 class="sec-title">{escape(title)}</h2>{sub}</div>'
    )


def activity_card(activity, image_url):

    place = escape(activity["place"])
    credit = ""

    if image_url:

        image_name = unquote(urlparse(image_url).path.split("/")[-2])
        source_url = (
            "https://commons.wikimedia.org/wiki/File:" + quote(image_name)
        )

        media = (
            f'<img src="{escape(image_url, quote=True)}" alt="{place}" '
            'loading="lazy">'
        )
        credit = (
            f'<div class="act-credit"><a href="{escape(source_url, quote=True)}" '
            'target="_blank" rel="noopener noreferrer">'
            'Photo source &amp; license</a></div>'
        )

    else:
        media = '<div class="act-empty">🧭</div>'

    return (
        f'<div class="act"><div class="act-media">{media}'
        f'<span class="act-place">{place}</span></div>'
        f'<p class="act-desc">{escape(activity["description"])}</p>'
        f'{credit}</div>'
    )


# Hero Banner

banner_path = Path(__file__).parent / "assets" / "travel_banner.jpg"

hero_image = ""

if banner_path.exists():

    banner_image = base64.b64encode(banner_path.read_bytes()).decode()

    hero_image = (
        f'<img class="hero-img" src="data:image/jpeg;base64,{banner_image}" '
        'alt="Travel destinations across India">'
    )

st.html(
    f"""
    <div class="hero">
        {hero_image}
        <div class="hero-overlay"></div>
        <div class="hero-content">
            <span class="brand-pill">✈️ AI Travel Planner</span>
            <h1 class="hero-title">Wander further.<br><em>Spend smarter.</em></h1>
            <p class="hero-sub">
                Personalized day-by-day itineraries, honest budget math and
                one-click trip PDFs, crafted by AI in seconds.
            </p>
            <div class="hero-stats">
                <span>🗺️ Smart itineraries</span>
                <span>💰 Budget optimizer</span>
                <span>📄 PDF export</span>
            </div>
        </div>
    </div>
    """
)


# Travel Input Form

with st.form("travel_form"):

    st.html(
        '<div class="form-head"><h3>Where to next?</h3>'
        '<span>Tell us your vibe. We&#39;ll handle the rest.</span></div>'
    )

    destination = st.text_input(
        "Destination",
        placeholder="e.g. Jaipur, Goa, Manali"
    )

    col1, col2 = st.columns(2)

    with col1:
        days = st.number_input(
            "Trip Duration (Days)",
            min_value=1,
            max_value=15,
            value=3,
            step=1
        )

    with col2:
        budget = st.number_input(
            "Total Budget (INR)",
            min_value=1,
            value=15000,
            step=500
        )

    interests = st.multiselect(
        "Travel Interests",
        options=[
            "History",
            "Culture",
            "Nature",
            "Adventure",
            "Food",
            "Shopping",
            "Relaxation"
        ]
    )

    submitted = st.form_submit_button(
        "Generate Travel Plan",
        width="stretch"
    )


# Generate Travel Plan

if submitted:

    st.session_state.pop("trip", None)

    if not destination.strip():
        st.error("Please enter a destination.")

    elif not interests:
        st.error("Please select at least one travel interest.")

    else:

        try:

            with st.spinner("Generating your personalized travel plan..."):

                travel_plan = generate_travel_plan(
                    destination.strip(),
                    days,
                    budget,
                    interests
                )

                budget_summary = calculate_budget(
                    travel_plan["budget"],
                    budget
                )

            # Preserve the plan so reruns (e.g. PDF download) keep it
            st.session_state["trip"] = {
                "travel_plan": travel_plan,
                "budget_summary": budget_summary,
                "days": days,
                "budget": budget,
                "interests": list(interests)
            }

            st.success("Travel plan generated successfully!")

        except ValueError:
            logger.exception("Travel plan validation failed")
            st.error(
                "Unable to generate a valid travel plan. "
                "Please try again."
            )

        except RuntimeError:
            logger.exception("Gemini request failed")
            st.error(
                "The AI service is experiencing high demand right now. "
                "Please try again in a moment."
            )

        except Exception:
            logger.exception("Travel plan generation failed")
            st.error(
                "Unable to generate or display the travel plan. "
                "Please try again later."
            )


# Display Travel Plan

if "trip" in st.session_state:

    trip = st.session_state["trip"]
    travel_plan = trip["travel_plan"]
    budget_summary = trip["budget_summary"]
    days = trip["days"]
    budget = trip["budget"]
    interests = trip["interests"]

    try:

        # Trip Overview (boarding pass)

        interest_chips = "".join(
            f'<span class="chip">{escape(interest)}</span>'
            for interest in interests
        )

        st.html(
            f"""
            <div class="pass">
                <div class="pass-main">
                    <div class="pass-eyebrow">✈ Boarding pass · Explore {escape(travel_plan['destination'])}</div>
                    <div class="pass-route">
                        <div><span class="pass-label">From</span><span class="pass-code">You</span></div>
                        <div class="pass-plane"></div>
                        <div><span class="pass-label">To</span><span class="pass-code">{escape(travel_plan['destination'])}</span></div>
                    </div>
                    <p class="pass-summary">{escape(travel_plan['trip_summary'])}</p>
                    <div class="pass-chips">{interest_chips}</div>
                </div>
                <div class="pass-stub">
                    <div><span class="pass-label">Duration</span><span class="pass-value">{days} Days</span></div>
                    <div><span class="pass-label">Traveler</span><span class="pass-value">Solo</span></div>
                    <div><span class="pass-label">Budget</span><span class="pass-value">₹{budget:,}</span></div>
                    <div class="barcode"></div>
                </div>
            </div>
            """
        )


        # Personalized Itinerary

        section_header(
            "Day by day",
            "Your Personalized Itinerary",
            "Hand-picked experiences for every part of your day."
        )

        periods = {
            "morning": "🌅 Morning",
            "afternoon": "☀️ Afternoon",
            "evening": "🌙 Evening"
        }

        # Fetch attraction images in parallel
        places = list({
            activity["place"]
            for day in travel_plan["itinerary"]
            for period in periods
            for activity in day[period]
        })

        with ThreadPoolExecutor(max_workers=8) as pool:
            images = dict(zip(places, pool.map(
                lambda place: get_attraction_image(
                    place, travel_plan["destination"]
                ),
                places
            )))

        for day in travel_plan["itinerary"]:

            with st.container(border=True, key=f"day_{day['day']}"):

                st.html(
                    f'<div class="day-head"><div class="day-badge">'
                    f'<small>DAY</small><b>{day["day"]:02d}</b></div>'
                    f'<h3 class="day-title">{escape(day["title"])}</h3></div>'
                )

                columns = st.columns(3)

                for column, (period, label) in zip(
                    columns, periods.items()
                ):

                    with column:

                        st.html(
                            f'<span class="period period-{period}">'
                            f'{label}</span>'
                        )

                        for activity in day[period]:
                            st.html(activity_card(
                                activity, images.get(activity["place"])
                            ))

        st.divider()


        # Interactive Travel Map

        section_header(
            "Explore on the map",
            "Interactive Travel Map",
            "Every stop pinned with real OpenStreetMap coordinates, "
            "in your planned visiting order."
        )

        map_holder = trip

        if "optimized" in trip:

            map_choice = st.segmented_control(
                "Plan on map",
                ["✨ Optimized Plan", "📋 Original Plan"],
                default="✨ Optimized Plan",
                key="map_plan"
            )

            if map_choice != "📋 Original Plan":
                map_holder = trip["optimized"]

        map_plan = map_holder["travel_plan"]

        if "geo" not in map_holder:

            map_progress = st.progress(
                0.0, text="📍 Pinning attractions on the map..."
            )

            try:
                map_holder["geo"] = build_stops(
                    map_plan,
                    progress=lambda fraction, place: map_progress.progress(
                        fraction, text=f"📍 Locating {place}..."
                    )
                )

            except GeocodingUnavailable:
                st.warning(
                    "The map service is temporarily unavailable. "
                    "Refresh the page to try again."
                )

            map_progress.empty()

        if "geo" in map_holder:

            map_center, map_stops, map_missing = map_holder["geo"]

            if not map_stops:

                st.info(
                    "We couldn't locate these attractions on the map."
                )

            else:

                map_days = sorted({stop["day"] for stop in map_stops})

                day_choice = st.segmented_control(
                    "Show on map",
                    ["🌍 Entire Trip"] + [f"Day {d}" for d in map_days],
                    default="🌍 Entire Trip",
                    key=f"map_day_{id(map_plan)}"
                )

                selected_day = (
                    int(day_choice.split()[-1])
                    if day_choice and day_choice.startswith("Day")
                    else None
                )

                legs = day_legs(map_stops)
                day_km = {
                    day: sum(leg["km"] for leg in day_legs_)
                    for day, day_legs_ in legs.items()
                }

                shown_days = [selected_day] if selected_day else map_days
                shown_stops = sum(
                    1 for stop in map_stops if stop["day"] in shown_days
                )
                shown_km = sum(day_km[day] for day in shown_days)
                total_places = len(map_stops) + len(map_missing)

                legend = "".join(
                    f'<span class="map-day" style="--c:{day_color(day)}">'
                    f'<i></i>Day {day} · {day_km[day]:.1f} km</span>'
                    for day in shown_days
                )

                st.html(
                    f"""
                    <div class="map-stats">
                        <div><span>Stops pinned</span><b>{shown_stops}</b>
                            <small>{len(map_stops)} of {total_places} located</small></div>
                        <div><span>Straight-line distance</span><b>{shown_km:.1f} km</b>
                            <small>{'Day ' + str(selected_day) if selected_day else 'Entire trip'}</small></div>
                        <div><span>Days on map</span><b>{len(shown_days)}</b>
                            <small>Click a marker for details</small></div>
                    </div>
                    <div class="map-legend">{legend}</div>
                    """
                )

                st_folium(
                    build_map(
                        map_stops,
                        map_plan["destination"],
                        map_center,
                        selected_day
                    ),
                    height=560,
                    use_container_width=True,
                    returned_objects=[],
                    key=f"travel_map_{id(map_plan)}_{selected_day}"
                )

                st.caption(
                    "📏 Distances are straight-line (as-the-crow-flies) "
                    "estimates between geocoded points; actual road "
                    "distances are usually longer. Dashed lines show "
                    "visiting order, not verified road routes. "
                    "Map data © OpenStreetMap contributors · "
                    "Geocoding by Nominatim."
                )

                with st.expander("📏 Distance breakdown (straight-line)"):

                    leg_rows = [
                        {
                            "Day": f"Day {day}",
                            "From": leg["from"],
                            "To": leg["to"],
                            "Distance": f"{leg['km']:.1f} km"
                        }
                        for day in shown_days
                        for leg in legs[day]
                    ]

                    if leg_rows:
                        st.table(leg_rows)
                    else:
                        st.write("Only one stop located for this selection.")

                if map_missing:
                    st.caption(
                        "📍 Couldn't locate on the map: "
                        + ", ".join(map_missing)
                    )

        st.divider()


        # Budget Summary

        section_header(
            "The numbers",
            "Budget Analysis",
            "Every rupee calculated, so there are no surprises."
        )

        col1, col2, col3, col4 = st.columns(4)

        with col1:
            st.metric(
                "Total Budget",
                f"₹{budget_summary['total_budget']:,.2f}"
            )

        with col2:
            st.metric(
                "Estimated Expenses",
                f"₹{budget_summary['total_expenses']:,.2f}"
            )

        with col3:
            st.metric(
                "Remaining Budget"
                if budget_summary["remaining_budget"] >= 0
                else "Over Budget By",
                f"₹{abs(budget_summary['remaining_budget']):,.2f}"
            )

        with col4:
            st.metric(
                "Budget Utilization",
                f"{budget_summary['budget_utilization']:.2f}%"
            )


        # Budget Utilization Progress Bar

        utilization = budget_summary["budget_utilization"]

        progress_width = min(utilization, 100)

        if budget_summary["budget_status"] == "Within Budget":
            progress_color = "#0F8B8D"
        else:
            progress_color = "#D94848"

        st.html(
            f"""
            <div style="margin:20px 0; color:#0E2433;">

                <div style="
                    display:flex;
                    justify-content:space-between;
                    margin-bottom:8px;
                    font-weight:600;
                ">
                    <span>Budget Utilization</span>
                    <span style="color:{progress_color};">
                        {utilization:.2f}%
                    </span>
                </div>

                <div style="
                    background-color:#EFE8DC;
                    border-radius:12px;
                    height:14px;
                    overflow:hidden;
                ">
                    <div style="
                        width:{progress_width}%;
                        background-color:{progress_color};
                        height:100%;
                        border-radius:12px;
                    "></div>
                </div>

                <div style="
                    display:flex;
                    justify-content:space-between;
                    margin-top:8px;
                    font-size:14px;
                    color:#6B7A86;
                ">
                    <span>
                        ₹{budget_summary['total_expenses']:,.2f} utilized
                    </span>
                    <span>
                        ₹{budget_summary['total_budget']:,.2f} total budget
                    </span>
                </div>

            </div>
            """
        )

        if budget_summary["budget_status"] == "Within Budget":

            st.success(
                "✓ Your estimated expenses are within your budget."
            )

        else:

            exceeded_amount = abs(
                budget_summary["remaining_budget"]
            )

            st.warning(
                f"⚠ Your estimated expenses exceed your budget "
                f"by ₹{exceeded_amount:,.2f}."
            )


        # Expense Categories

        expense_labels = {
            "accommodation": "Accommodation",
            "food": "Food",
            "local_transportation": "Local Transportation",
            "sightseeing_and_activities": "Sightseeing and Activities"
        }

        expense_table = []

        for category, label in expense_labels.items():

            expense_table.append({
                "Expense Category": label,
                "Estimated Cost (INR)": (
                    travel_plan["budget"][category]
                )
            })

        chart_col1, chart_col2 = st.columns(2)


        # Donut Chart

        with chart_col1:

            st.subheader("Expense Distribution")

            if budget_summary["total_expenses"] > 0:

                pie_fig = px.pie(
                    expense_table,
                    names="Expense Category",
                    values="Estimated Cost (INR)",
                    hole=0.60,
                    template="plotly_white",
                    color_discrete_sequence=[
                        "#0F8B8D",
                        "#0E2433",
                        "#F4B740",
                        "#F2643D"
                    ]
                )

                pie_fig.update_traces(
                    textposition="inside",
                    textinfo="percent",
                    hovertemplate=(
                        "%{label}<br>"
                        "Estimated Cost: ₹%{value:,.2f}<br>"
                        "Percentage: %{percent}"
                        "<extra></extra>"
                    )
                )

                pie_fig.update_layout(
                    paper_bgcolor="#FFFFFF",
                    plot_bgcolor="#FFFFFF",
                    font=dict(color="#0E2433", family="Plus Jakarta Sans, sans-serif"),
                    annotations=[
                        dict(
                            text=(
                                f"<b>₹{budget_summary['total_expenses']:,.0f}</b>"
                                "<br>Total Expenses"
                            ),
                            x=0.5,
                            y=0.5,
                            font_size=14,
                            showarrow=False
                        )
                    ],
                    legend=dict(
                        orientation="h",
                        y=-0.1,
                        x=0.5,
                        xanchor="center"
                    ),
                    margin=dict(t=15, b=50, l=15, r=15),
                    height=320
                )

                st.plotly_chart(
                    pie_fig,
                    width="stretch",
                    theme=None
                )

            else:
                st.info("No estimated expenses to visualize.")


        # Budget Comparison Bar Chart

        with chart_col2:

            st.subheader("Budget Comparison")

            comparison_data = [
                {
                    "Category": "Total Budget",
                    "Amount": budget_summary["total_budget"]
                },
                {
                    "Category": "Estimated Expenses",
                    "Amount": budget_summary["total_expenses"]
                }
            ]

            if budget_summary["budget_status"] == "Within Budget":
                expense_color = "#0F8B8D"
            else:
                expense_color = "#D94848"

            bar_fig = px.bar(
                comparison_data,
                x="Category",
                y="Amount",
                color="Category",
                text="Amount",
                template="plotly_white",
                color_discrete_map={
                    "Total Budget": "#0E2433",
                    "Estimated Expenses": expense_color
                }
            )

            bar_fig.update_traces(
                texttemplate="₹%{y:,.0f}",
                textposition="outside",
                cliponaxis=False,
                hovertemplate=(
                    "%{x}<br>"
                    "Amount: ₹%{y:,.2f}"
                    "<extra></extra>"
                )
            )

            bar_fig.update_layout(
                paper_bgcolor="#FFFFFF",
                plot_bgcolor="#FFFFFF",
                font=dict(color="#0E2433", family="Plus Jakarta Sans, sans-serif"),
                showlegend=False,
                xaxis_title=None,
                yaxis_title="Amount (INR)",
                yaxis=dict(
                    gridcolor="#EFE8DC",
                    range=[
                        0,
                        max(
                            budget_summary["total_budget"],
                            budget_summary["total_expenses"]
                        ) * 1.2
                    ]
                ),
                margin=dict(t=30, b=50, l=15, r=15),
                height=320
            )

            st.plotly_chart(
                bar_fig,
                width="stretch",
                theme=None
            )


        # Expense Breakdown Table

        st.subheader("Estimated Expense Breakdown")

        formatted_table = []

        for expense in expense_table:

            formatted_table.append({
                "Expense Category": expense["Expense Category"],
                "Estimated Cost (INR)": (
                    f"₹{expense['Estimated Cost (INR)']:,.2f}"
                )
            })

        st.table(formatted_table)

        st.info(
            "All prices are AI-generated estimates, "
            "not verified real-time prices. "
            "Intercity transportation expenses are excluded."
        )


        # PDF Download

        st.divider()

        st.html(
            '<div class="export"><div class="export-icon">📄</div><div>'
            '<h3>Take your trip offline</h3>'
            '<p>A beautifully formatted PDF with your full itinerary and '
            'budget, ready to print or share.</p></div></div>'
        )

        if "pdf" not in trip:
            trip["pdf"] = generate_pdf(
                travel_plan,
                budget_summary,
                days,
                interests,
                budget
            )

        file_name = "".join(
            c if c.isalnum() else "_"
            for c in travel_plan["destination"]
        ).strip("_") or "Trip"

        st.download_button(
            "📄 Download Travel Plan (PDF)",
            data=trip["pdf"],
            file_name=f"{file_name}_Travel_Plan.pdf",
            mime="application/pdf",
            on_click="ignore",
            width="stretch"
        )


        # Smart Budget Optimizer

        if (
            budget_summary["budget_status"] == "Over Budget"
            or "optimized" in trip
        ):

            st.divider()

            section_header(
                "Smart Budget Optimizer",
                "Same trip. Smarter spend.",
                "Affordable stays, cheaper rides, local food and free experiences."
            )

            if "optimized" not in trip:

                st.write(
                    "Your trip exceeds your budget. Get a revised plan "
                    "with affordable stays, cheaper transport, "
                    "economical food and free or low-cost activities."
                )

                if st.button("💡 Optimize My Budget", width="stretch"):

                    try:

                        with st.spinner("Optimizing your travel plan..."):

                            optimized_plan = optimize_travel_plan(
                                travel_plan,
                                days,
                                budget,
                                interests
                            )

                            trip["optimized"] = {
                                "travel_plan": optimized_plan,
                                "budget_summary": calculate_budget(
                                    optimized_plan["budget"],
                                    budget
                                )
                            }

                        # Refresh so the map and comparison show the new plan
                        st.rerun()

                    except Exception:
                        logger.exception("Budget optimization failed")
                        st.error(
                            "Unable to optimize the travel plan. "
                            "Please try again."
                        )

            if "optimized" in trip:

                optimized_plan = trip["optimized"]["travel_plan"]
                optimized_summary = trip["optimized"]["budget_summary"]
                comparison = compare_budgets(
                    budget_summary,
                    optimized_summary
                )

                # Side-by-side comparison

                plan_columns = st.columns(2)

                for column, title, summary, card_key in zip(
                    plan_columns,
                    ["📋 Original Plan", "✨ Optimized Plan"],
                    [budget_summary, optimized_summary],
                    ["plan_original", "plan_optimized"]
                ):

                    with column:

                        with st.container(border=True, key=card_key):

                            st.subheader(title)

                            st.metric(
                                "Estimated Expenses",
                                f"₹{summary['total_expenses']:,.2f}"
                            )

                            st.metric(
                                "Budget Utilization",
                                f"{summary['budget_utilization']:.2f}%"
                            )

                            if summary["budget_status"] == "Within Budget":
                                st.success("✓ Within Budget")
                            else:
                                st.warning(
                                    "⚠ Over Budget by "
                                    f"₹{abs(summary['remaining_budget']):,.2f}"
                                )

                savings_class = (
                    "savings" if comparison["savings"] > 0
                    else "savings savings-neg"
                )

                st.html(
                    f'<div class="{savings_class}">'
                    '<div><span class="sav-label">Total Savings</span>'
                    f'<span class="sav-value">₹{comparison["savings"]:,.2f}</span></div>'
                    '<div><span class="sav-label">Savings Percentage</span>'
                    f'<span class="sav-value">{comparison["savings_percentage"]:.2f}%</span></div>'
                    '</div>'
                )

                if comparison["savings"] <= 0:
                    st.info(
                        "The optimized plan did not reduce estimated "
                        "expenses. Try generating a new plan."
                    )

                elif optimized_summary["budget_status"] == "Over Budget":
                    st.info(
                        "Even with savings, a realistic trip still "
                        "exceeds your budget. Consider increasing the "
                        "budget or shortening the trip."
                    )

                # Category comparison

                st.subheader("Expense Comparison by Category")

                st.table([
                    {
                        "Expense Category": label,
                        "Original (INR)": (
                            f"₹{travel_plan['budget'][key]:,.2f}"
                        ),
                        "Optimized (INR)": (
                            f"₹{optimized_plan['budget'][key]:,.2f}"
                        ),
                        "Savings (INR)": (
                            f"₹{travel_plan['budget'][key] - optimized_plan['budget'][key]:,.2f}"
                        )
                    }
                    for key, label in expense_labels.items()
                ])

                # Optimized itinerary

                with st.expander("🗓️ View Optimized Itinerary"):

                    st.write(optimized_plan["trip_summary"])

                    for day in optimized_plan["itinerary"]:

                        st.markdown(
                            f"#### Day {day['day']} — {day['title']}"
                        )

                        for period, label in periods.items():

                            for activity in day[period]:

                                st.markdown(
                                    f"**{label}: {activity['place']}** — "
                                    f"{activity['description']}"
                                )

                # Optimized PDF Download

                if "pdf" not in trip["optimized"]:
                    trip["optimized"]["pdf"] = generate_pdf(
                        optimized_plan,
                        optimized_summary,
                        days,
                        interests,
                        budget,
                        plan_label="Your budget-optimized travel plan"
                    )

                st.download_button(
                    "📄 Download Optimized Travel Plan (PDF)",
                    data=trip["optimized"]["pdf"],
                    file_name=f"{file_name}_Optimized_Travel_Plan.pdf",
                    mime="application/pdf",
                    on_click="ignore",
                    width="stretch",
                    key="optimized_pdf"
                )

    except Exception:
        logger.exception("Travel plan display failed")
        st.error(
            "Unable to display the travel plan. "
            "Please try again later."
        )
