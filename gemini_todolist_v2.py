import asyncio
import json
from datetime import datetime, timezone, timedelta
from telegram import Update
# --- Import MessageHandler and filters ---
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, filters, ContextTypes  # <-- CHANGED
import dateparser
import google.generativeai as genai

# --- Configuration ---
# Paste your API keys directly here.
# Note: For better security, using environment variables is recommended,
# but for simplicity, we are setting them directly in this script.

BOT_TOKEN = "8339587632:AAEHTEIN0T--IjVatAauBdS4YhRTPHsFsAI"  # PASTE YOUR TELEGRAM BOT TOKEN HERE
GEMINI_API_KEY = "AIzaSyA63udXk0GFfFkt7CvVWBddzbhbESYN33Y"  # PASTE YOUR GEMINI API KEY HERE

# Check if the keys are provided
if not BOT_TOKEN or "YOUR_TELEGRAM_BOT_TOKEN" in BOT_TOKEN:
    print("❌ ERROR: Bot token is missing.")
    print("Please paste your BOT_TOKEN directly into the script.")
    exit()

if not GEMINI_API_KEY or "YOUR_GEMINI_API_KEY" in GEMINI_API_KEY:
    print("❌ ERROR: Gemini API key is missing.")
    print("Please paste your GEMINI_API_KEY directly into the script.")
    exit()

# Configure the Gemini API
genai.configure(api_key=GEMINI_API_KEY)
model = genai.GenerativeModel('gemini-2.5-flash')  # Using gemini-1.5-flash which is also a great choice


# === Gemini-Powered Language Understanding ===
async def parse_reminder_with_gemini(text: str):
    """
    Uses the Gemini API to parse the user's request and extract the
    datetime and reminder message.
    """
    # Get the current time in Myanmar (UTC+6:30) to provide accurate context to the AI
    myanmar_tz = timezone(timedelta(hours=6, minutes=30))
    now = datetime.now(myanmar_tz)
    now_str = now.strftime('%Y-%m-%d %H:%M:%S %Z')

    # This prompt is more robust, telling the AI how to format its output and how to fail gracefully.
    prompt = f"""
    You are a highly precise JSON-generating assistant for a Telegram reminder bot in Myanmar.
    Your SOLE purpose is to analyze a user's request in Burmese and extract reminder details.

    **CRITICAL INSTRUCTIONS:**
    1.  **Current Context:** The current date and time in Myanmar (UTC+6:30) is: {now_str}. All relative times ('tomorrow', 'in 5 minutes') MUST be calculated from this reference point.
    2.  **Output Format:** Your output MUST BE a single, raw JSON object. Do NOT include any explanatory text, markdown formatting, or anything other than the JSON itself.
    3.  **JSON Schema:**
        - On success: `{{"datetime": "YYYY-MM-DD HH:MM:SS", "message": "The reminder text"}}`
        - If you CANNOT confidently determine a specific date and time: `{{"error": "Could not determine a specific time."}}`

    Analyze the following user request: "{text}"

    **Example 1 (Success):**
    User request: "မနက်ဖြန် ညနေ ၅ နာရီမှာ project အကြောင်း ဆွေးနွေးရန်"
    Your JSON output:
    {{
        "datetime": "{(now + timedelta(days=1)).strftime('%Y-%m-%d')} 17:00:00",
        "message": "project အကြောင်း ဆွေးနွေးရန်"
    }}

    **Example 2 (Success):**
    User request: "နောက် မိနစ် ၃၀ ကြာရင် ဆေးသောက်ဖို့ သတိပေးပါ"
    Your JSON output:
    {{
        "datetime": "{(now + timedelta(minutes=30)).strftime('%Y-%m-%d %H:%M:%S')}",
        "message": "ဆေးသောက်ဖို့ သတိပေးပါ"
    }}

    **Example 3 (Failure):**
    User request: "Meeting for project"
    Your JSON output:
    {{
        "error": "Could not determine a specific time."
    }}

    Now, process the request.
    """
    response_text = ""
    try:
        response = await model.generate_content_async(prompt)
        response_text = response.text
        # Clean up the response to extract only the JSON part
        json_text = response_text.strip().replace("```json", "").replace("```", "").strip()
        parsed_data = json.loads(json_text)

        # Handle the custom error case we defined in the prompt
        if "error" in parsed_data:
            print(f"Gemini couldn't determine a time: {parsed_data['error']}")
            return None

        return parsed_data
    except json.JSONDecodeError:
        # This is crucial for debugging: it shows us what the AI sent back that wasn't valid JSON.
        print(f"Error: Failed to decode JSON. AI response was:\n---\n{response_text}\n---")
        return None
    except Exception as e:
        print(f"An unexpected error occurred during Gemini processing: {e}")
        return None


# === Telegram Commands ===
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Sends a welcome message when the /start command is issued."""
    await update.message.reply_text(
        "👋 မင်္ဂလာပါ! ကျွန်တော်ကသင့်ကိုသတိပေးနိုင်တဲ့ Botဖြစ်ပါတယ်။\n\n"
        "သင်၏သတိပေးလိုတဲ့ အချိန်နဲ့ အကြောင်းအရာများကိုရိုက်ထည့်နိုင်ပါပြီ။\n\n"
        "📝 ဥပမာ:\n"
        "• မနက်ဖြန်မနက် ၈နာရီ စာဖတ်ဖို့ သတိပေးပါ\n"
        "• နောက် ၁၅ မိနစ်နေရင် မီးပိတ်ဖို့ ပြောပေး\n"
    )


async def set_reminder(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Sets a reminder using the Gemini API based on any text message."""
    # --- Get the full message text directly ---
    full_text = update.message.text  # <-- CHANGED
    if not full_text:
        # This case is rare for text messages but good practice to keep.
        await update.message.reply_text("⚠️ Please provide a time and a message for the reminder.")
        return

    processing_message = await update.message.reply_text("🤔 သင်၏စာကို စစ်ဆေးနေပါသည်... ခဏစောင့်ပါ...")

    try:
        # Call the Gemini API to understand the user's request
        parsed_data = await parse_reminder_with_gemini(full_text)

        if not parsed_data or "datetime" not in parsed_data or "message" not in parsed_data:
            await processing_message.edit_text(
                "❌ တောင်းပန်ပါသည်။ အချိန်နှင့်စာကို ကောင်းစွာနားမလည်ပါ။ ကျေးဇူးပြု၍ ပုံစံပြောင်းပြီး ထပ်ကြိုးစားကြည့်ပါ။")
            return

        time_str = parsed_data["datetime"]
        message_text = parsed_data["message"]

        # Convert the string time from Gemini into a datetime object
        # The dateparser library is excellent at handling various formats.
        parsed_time = dateparser.parse(time_str)

        if not parsed_time:
            await processing_message.edit_text(
                "❌ Bot မှ အချိန်ကို နားမလည်နိုင်ပါ။ ကျေးဇူးပြု၍ ထပ်ကြိုးစားပါ။")
            return

        # Make the parsed time timezone-aware to compare correctly with now()
        myanmar_tz = timezone(timedelta(hours=6, minutes=30))
        if parsed_time.tzinfo is None:
            parsed_time = parsed_time.replace(tzinfo=myanmar_tz)

        now = datetime.now(myanmar_tz)
        delay = (parsed_time - now).total_seconds()

        if delay <= 0:
            await processing_message.edit_text(
                "⏰ သင်သတ်မှတ်လိုက်သောအချိန်သည် ကျော်လွန်သွားပါပြီ။ ကျေးဇူးပြု၍ မရောက်သေးတဲ့အချိန်တစ်ခုကို သတ်မှတ်ပါ။")
            return

        # Schedule the reminder
        context.job_queue.run_once(send_reminder, delay, chat_id=update.effective_chat.id,
                                   data={'message': message_text})

        await processing_message.edit_text(
            f"✅ သတိပေးချက်ကို အောင်မြင်စွာ သတ်မှတ်ပြီးပါပြီ!\n\n"
            f"🕒 အချိန်: {parsed_time.strftime('%Y-%m-%d %H:%M:%S')}\n"
            f"💬 စာ: {message_text}"
        )

    except Exception as e:
        await processing_message.edit_text(f"❌ အမှားအယွင်းတစ်ခု ဖြစ်ပွားခဲ့သည်: {e}")


async def send_reminder(context: ContextTypes.DEFAULT_TYPE):
    """Sends the reminder message to the user."""
    job = context.job
    message_text = job.data['message']
    await context.bot.send_message(chat_id=job.chat_id, text=f"🔔 သတိပေးချက်: {message_text}")


def main():
    """Starts the bot."""
    print("🤖 Gemini-powered Reminder Bot is starting...")

    app = ApplicationBuilder().token(BOT_TOKEN).build()

    # Add command handlers
    app.add_handler(CommandHandler("start", start))

    # --- Use MessageHandler for setting reminders ---
    # This now listens for any text that is NOT a command (like /start)
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, set_reminder))  # <-- CHANGED

    print("✅ Bot is running!")
    app.run_polling()


if __name__ == "__main__":
    main()