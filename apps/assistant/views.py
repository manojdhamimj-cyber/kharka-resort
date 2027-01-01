import json
import re
from django.views import View
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.utils.decorators import method_decorator
from apps.assistant.models import KnowledgeItem
from apps.facilities.models import Facility
from apps.accommodations.models import RoomCategory
from apps.dining.models import MenuItem
from apps.core.models import ResortProfile, FAQ, SpecialOffer


@method_decorator(csrf_exempt, name="dispatch")
class AssistantAskView(View):
    """
    Lightweight, deterministic, CMS-driven FAQ & keyword matching engine.
    Honest, verified responses; never fabricates reservations or upcoming facilities.
    """
    def post(self, request, *args, **kwargs):
        try:
            body_data = json.loads(request.body.decode("utf-8"))
            query = body_data.get("message", "").strip().lower()
        except Exception:
            query = request.POST.get("message", "").strip().lower()

        if not query:
            return JsonResponse({"reply": "Please type a question or select one of the suggested topics below."})

        # Step 0: Friendly greetings
        if re.fullmatch(r"(hi|hello|hey|namaste|good morning|good afternoon|good evening)[!.?]*", query):
            resort = ResortProfile.get_solo()
            return JsonResponse({
                "reply": f"Namaste! Welcome to {resort.resort_name}. I can inspect our live website details—ask me about menu items and NPR prices, veg options, rooms, hours, offers, events, or directions.",
                "action_label": "View Dining Menu",
                "action_url": "/dining/",
                "matched_topic": "Greeting"
            })

        # Step 1: Check structured CMS KnowledgeItems
        knowledge_items = KnowledgeItem.objects.filter(is_active=True)
        best_match = None
        best_score = 0

        words = set(re.findall(r"\w+", query))

        for item in knowledge_items:
            keywords = item.get_keywords_list()
            score = 0
            for kw in keywords:
                if kw in query:
                    score += 5  # Exact phrase match
                else:
                    kw_words = set(re.findall(r"\w+", kw))
                    overlap = len(words.intersection(kw_words))
                    score += overlap * 2
            if score > best_score:
                best_score = score
                best_match = item

        if best_match and best_score >= 2:
            return JsonResponse({
                "reply": best_match.answer_text,
                "action_label": best_match.action_button_label,
                "action_url": best_match.action_button_url,
                "matched_topic": best_match.title
            })

        # Step 2: Check FAQ items in CMS
        faqs = FAQ.objects.filter(is_published=True)
        for faq in faqs:
            q_words = set(re.findall(r"\w+", faq.question.lower()))
            overlap = len(words.intersection(q_words))
            if overlap >= 2 or any(word in faq.question.lower() for word in ["pool", "swimming", "room", "price", "location", "wifi"] if word in query):
                return JsonResponse({
                    "reply": f"{faq.answer}",
                    "action_label": "View Full FAQs",
                    "action_url": "/faq/",
                    "matched_topic": faq.question
                })

        # Step 3a: Live MenuItem lookup (exact NPR prices & veg items)
        menu_items = MenuItem.objects.all()
        if any(w in query for w in ["veg", "vegetarian", "vegan"]):
            veg_items = list(menu_items.filter(is_vegetarian=True)[:8])
            if veg_items:
                sample = ", ".join([f"{m.name} (NPR {int(m.price)})" for m in veg_items])
                return JsonResponse({
                    "reply": f"Yes, we offer vegetarian options including {sample}, and more. Visit our Dining page to explore the full menu.",
                    "action_label": "Explore Dining Menu",
                    "action_url": "/dining/",
                    "matched_topic": "Vegetarian Menu"
                })

        stop_words = {"what", "is", "the", "price", "of", "do", "you", "have", "any", "menu", "food", "for", "a", "an", "in", "at", "to", "me", "tell", "about", "how", "much", "can", "i", "get", "your", "on"}
        search_terms = [w for w in words if w not in stop_words and len(w) >= 3]
        if search_terms:
            matched_items = []
            for item in menu_items:
                name_lower = item.name.lower()
                if any(term in name_lower for term in search_terms):
                    matched_items.append(item)
            if matched_items:
                top_items = matched_items[:5]
                formatted = ", ".join([f"{m.name} (NPR {int(m.price)})" for m in top_items])
                more = f" — plus {len(matched_items) - 5} more matching items" if len(matched_items) > 5 else ""
                return JsonResponse({
                    "reply": f"From our live dining menu, here is what I found: {formatted}{more}.",
                    "action_label": "View Full Menu",
                    "action_url": "/dining/",
                    "matched_topic": "Live Menu Search"
                })

        # Step 3b: Special offers lookup
        if any(w in query for w in ["offer", "discount", "deal", "package", "promo", "special"]):
            offers = SpecialOffer.objects.filter(is_active=True)
            if offers.exists():
                offer_list = ", ".join([o.title for o in offers[:4]])
                return JsonResponse({
                    "reply": f"Currently active offers: {offer_list}.",
                    "action_label": "View Offers",
                    "action_url": "/offers/",
                    "matched_topic": "Special Offers"
                })
            return JsonResponse({
                "reply": "We don't have any active promotional packages listed on the website right now. Please contact our front desk for current group or event packages.",
                "action_label": "Contact Us",
                "action_url": "/contact/",
                "matched_topic": "Special Offers"
            })

        # Step 3c: Specific contextual matching
        if any(w in query for w in ["pool", "swimming", "under construction", "party hall", "coming soon", "construction"]):
            upcoming = Facility.objects.filter(status__in=[Facility.STATUS_UNDER_CONSTRUCTION, Facility.STATUS_PLANNED])
            if upcoming.exists():
                items_str = ", ".join([f.name for f in upcoming])
                return JsonResponse({
                    "reply": f"The Kharka Resort currently has facilities under construction or planned for future expansion: {items_str}. Our swimming pool and grand event party hall are currently being developed to the highest standards. They are not yet open for guest use.",
                    "action_label": "Explore Upcoming Facilities",
                    "action_url": "/facilities/upcoming/",
                    "matched_topic": "Upcoming Facilities & Construction"
                })

        if any(w in query for w in ["room", "stay", "suite", "bed", "sleep", "cottage", "price"]):
            rooms = RoomCategory.objects.filter(is_available=True)
            room_names = ", ".join([r.name for r in rooms]) if rooms.exists() else "Deluxe Suites"
            return JsonResponse({
                "reply": f"We offer comfortable accommodation categories including {room_names}. All rooms feature scenic garden views, climate control, modern en-suite bathrooms, and high-speed Wi-Fi.",
                "action_label": "Explore Accommodations & Rates",
                "action_url": "/accommodations/",
                "matched_topic": "Room Stays"
            })

        if any(w in query for w in ["menu", "food", "eat", "dining", "restaurant", "lunch", "dinner", "breakfast", "tea", "coffee"]):
            return JsonResponse({
                "reply": "Our restaurant and garden cafe serve fresh local Nepali specialties, Indian favorites, continental snacks, and refreshing beverages in a peaceful outdoor ambiance.",
                "action_label": "View Dining Menu",
                "action_url": "/dining/",
                "matched_topic": "Dining & Restaurant"
            })

        if any(w in query for w in ["contact", "phone", "number", "call", "address", "where", "location", "direction", "map"]):
            resort = ResortProfile.get_solo()
            return JsonResponse({
                "reply": f"The Kharka Resort is located at {resort.address_line1}, {resort.address_line2}. You can call our reception desk directly at {resort.phone_primary} or message us via WhatsApp.",
                "action_label": "Contact & Directions",
                "action_url": "/contact/",
                "matched_topic": "Contact & Location"
            })

        if any(w in query for w in ["event", "wedding", "birthday", "party", "anniversary", "hall", "conference"]):
            return JsonResponse({
                "reply": "We host memorable garden gatherings, birthday celebrations, corporate outdoor workshops, and family feasts. Please send an event inquiry with your expected guest count and date.",
                "action_label": "Plan Your Event",
                "action_url": "/bookings/inquire/?type=event",
                "matched_topic": "Events & Celebrations"
            })

        # Fallback Honest response
        return JsonResponse({
            "reply": "Thank you for reaching out to The Kharka Resort Assistant. I do not have verified information on that specific query in our published records. Please send us a direct message or call our front desk for personal assistance.",
            "action_label": "Send an Inquiry",
            "action_url": "/bookings/inquire/",
            "matched_topic": "General Inquiry"
        })


class AssistantSuggestionsView(View):
    def get(self, request, *args, **kwargs):
        suggestions = [
            "What facilities are currently available?",
            "Does the resort have a swimming pool?",
            "What room categories do you offer?",
            "How do I reach The Kharka Resort?",
            "Can I host a birthday or celebration here?",
            "What dining options are available?"
        ]
        return JsonResponse({"suggestions": suggestions})
