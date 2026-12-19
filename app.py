from flask import Flask, render_template, request, redirect
from models import db, Chore, Completion
from datetime import datetime, date, timedelta
import calendar as calendar_module
import platform
import subprocess
import threading

app = Flask(__name__)

# Secret key for sessions
app.secret_key = 'your-secret-key-change-this'

# Database configuration
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///chores.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

# Initialize database with app
db.init_app(app)

# Create tables on first run
with app.app_context():
    db.create_all()

@app.route('/')
def home():
    all_chores = Chore.query.all()
    todays_chores = [chore for chore in all_chores if chore.is_due_today() and not chore.completed]
    completed_today = [chore for chore in all_chores if chore.completed]
    overdue_chores = [chore for chore in all_chores if chore.is_overdue()]
    
    today_date = datetime.now().strftime('%A, %B %d, %Y')
    
    return render_template('home.html', 
                         chores=todays_chores, 
                         completed_chores=completed_today,
                         overdue_chores=overdue_chores,
                         today_date=today_date)

@app.route('/toggle/<int:chore_id>', methods=['POST'])
def toggle_chore(chore_id):
    from flask import redirect
    from datetime import date
    
    chore = Chore.query.get_or_404(chore_id)
    chore.completed = not chore.completed
    
    if chore.completed:
        chore.last_completed = datetime.now()
        # Only add completion if one doesn't already exist for today
        today = date.today()
        existing_today = Completion.query.filter(
            Completion.chore_id == chore.id,
            db.func.date(Completion.completed_at) == today
        ).first()
        
        if not existing_today:
            completion = Completion(chore_id=chore.id)
            db.session.add(completion)
    else:
        # If unchecking, remove today's completion entry
        today = date.today()
        completion_today = Completion.query.filter(
            Completion.chore_id == chore.id,
            db.func.date(Completion.completed_at) == today
        ).first()
        
        if completion_today:
            db.session.delete(completion_today)
    
    db.session.commit()
    return redirect('/')

@app.route('/chores')
def chores():
    all_chores = Chore.query.all()
    return render_template('chores.html', chores=all_chores)

@app.route('/about')
def about():
    return render_template('about.html')

@app.route('/edit/<int:chore_id>', methods=['GET', 'POST'])
def edit_chore(chore_id):
    chore = Chore.query.get_or_404(chore_id)
    
    if request.method == 'POST':
        from datetime import datetime
        
        chore.name = request.form['name']
        chore.description = request.form.get('description') or None
        chore.priority = int(request.form['priority'])
        chore.frequency = request.form['frequency']
        chore.frequency_details = request.form.get('frequency_details') or None
        chore.completed = request.form.get('completed') == 'on'
        
        # IMPORTANT: Capture and save start_date
        start_date_str = request.form.get('start_date')
        if start_date_str:
            chore.start_date = datetime.strptime(start_date_str, '%Y-%m-%d')
        
        db.session.commit()
        return redirect('/chores')
    
    return render_template('edit_chore.html', chore=chore)

@app.route('/add', methods=['GET', 'POST'])
def add_chore():
    if request.method == 'POST':
        name = request.form['name']
        description = request.form.get('description') or None
        priority = int(request.form['priority'])
        frequency = request.form['frequency']
        frequency_details = request.form.get('frequency_details') or None
        
        from datetime import datetime
        
        # Get start date from form
        start_date_str = request.form.get('start_date')
        if start_date_str:
            start_date = datetime.strptime(start_date_str, '%Y-%m-%d')
        else:
            start_date = datetime.now()
        
        # VALIDATE: Check if date is in the past
        today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        selected_date = start_date.replace(hour=0, minute=0, second=0, microsecond=0)
        
        if selected_date < today:
            from flask import flash
            flash('❌ Error: Chore cannot be added to a past date. Please select today or a future date.', 'danger')
            return render_template('add_chore.html')
        
        new_chore = Chore(
            name=name,
            description=description,
            priority=priority,
            frequency=frequency,
            frequency_details=frequency_details,
            start_date=start_date
        )
        
        db.session.add(new_chore)
        db.session.commit()
        return redirect('/chores')
    
    return render_template('add_chore.html')

@app.route('/stats')
def stats():
    from datetime import datetime, timedelta
    
    all_chores = Chore.query.all()
    
    # Calculate stats for each chore
    chore_stats = []
    for chore in all_chores:
        chore_stats.append({
            'chore': chore,
            'streak': chore.get_current_streak(),
            'completion_rate': chore.get_completion_percentage(),
            'total_completions': chore.get_completion_count(),
            'frequency': chore.get_due_description()
        })
    
    # Calculate overall stats
    total_completions = sum(c['total_completions'] for c in chore_stats)
    avg_completion_rate = sum(c['completion_rate'] for c in chore_stats) / len(chore_stats) if chore_stats else 0
    total_streaks = sum(c['streak'] for c in chore_stats)
    
    # Get monthly completion data (last 6 months)
    monthly_data = {}
    for i in range(6, -1, -1):
        month_date = datetime.now() - timedelta(days=30*i)
        month_key = month_date.strftime('%b %Y')
        monthly_completions = 0
        
        for chore in all_chores:
            for completion in chore.completions:
                if (completion.completed_at.year == month_date.year and 
                    completion.completed_at.month == month_date.month):
                    monthly_completions += 1
        
        monthly_data[month_key] = monthly_completions
    
    # Achievement badges logic
    badges = []
    if total_completions >= 10:
        badges.append({'name': 'Getting Started', 'icon': '🚀', 'desc': '10+ completions'})
    if total_completions >= 50:
        badges.append({'name': 'On a Roll', 'icon': '🔥', 'desc': '50+ completions'})
    if total_completions >= 100:
        badges.append({'name': 'Champion', 'icon': '👑', 'desc': '100+ completions'})
    if avg_completion_rate >= 75:
        badges.append({'name': 'Consistent', 'icon': '⭐', 'desc': '75%+ completion rate'})
    if total_streaks >= 10:
        badges.append({'name': 'Streak Master', 'icon': '💪', 'desc': '10+ day streak'})
    
    return render_template('stats.html',
                         chores=all_chores,
                         chore_stats=chore_stats,
                         total_completions=total_completions,
                         avg_completion_rate=avg_completion_rate,
                         total_streaks=total_streaks,
                         monthly_data=monthly_data,
                         badges=badges)

@app.route('/delete/<int:chore_id>', methods=['POST'])
def delete_chore(chore_id):
    from flask import redirect
    chore = Chore.query.get_or_404(chore_id)
    db.session.delete(chore)
    db.session.commit()
    return redirect('/chores')

def isOrdinalDateMatch(test_date, ordinal_string):
    """Check if test_date matches any of the ordinal days in ordinal_string"""
    from datetime import datetime, timedelta
    
    ordinals = [o.strip() for o in ordinal_string.split(',')]
    day_name = test_date.strftime('%A')
    
    for ordinal in ordinals:
        # Parse "1st Friday" format
        try:
            parts = ordinal.split()
            if len(parts) != 2:
                continue
            
            ordinal_num_str = parts[0]  # "1st", "2nd", etc.
            target_day_name = parts[1]   # "Friday", etc.
            
            # Only check if day names match
            if target_day_name != day_name:
                continue
            
            # Extract the number (1st -> 1, 2nd -> 2, etc.)
            ordinal_map = {'1st': 1, '2nd': 2, '3rd': 3, '4th': 4, '5th': 5}
            target_ordinal = ordinal_map.get(ordinal_num_str)
            
            if target_ordinal is None:
                continue
            
            # Count which occurrence of this day of week we're on
            year = test_date.year
            month = test_date.month
            day_of_month = test_date.day
            
            # Count occurrences from start of month
            occurrence_count = 0
            for d in range(1, day_of_month + 1):
                check_date = datetime(year, month, d)
                if check_date.strftime('%A') == day_name:
                    occurrence_count += 1
            
            if occurrence_count == target_ordinal:
                return True
                
        except Exception as e:
            print(f"Error parsing ordinal: {ordinal}, {e}")
            continue
    
    return False

@app.route('/calendar')
def calendar():
    
    # Get current month/year and view type
    today = datetime.now()
    year = int(request.args.get('year', today.year))
    month = int(request.args.get('month', today.month))
    view = request.args.get('view', 'monthly')  # 'monthly' or 'weekly'
    
    # Get all chores
    all_chores = Chore.query.all()
    
    # Calculate overdue chores
    overdue_chores = [chore for chore in all_chores if chore.is_overdue()]
    
    # Calculate upcoming chores (next 7 days)
    upcoming_chores = []
    for i in range(1, 8):
        future_date = today + timedelta(days=i)
        future_date_str = future_date.strftime('%A')
        
        for chore in all_chores:
            if chore.completed or chore.frequency == 'once':
                continue
            
            if chore.frequency == 'daily':
                upcoming_chores.append({'chore': chore, 'date': future_date, 'days_away': i})
            elif chore.frequency == 'weekly' and chore.frequency_details:
                due_days = [d.strip() for d in chore.frequency_details.split(',')]
                if future_date_str in due_days:
                    upcoming_chores.append({'chore': chore, 'date': future_date, 'days_away': i})
            elif chore.frequency == 'monthly' and chore.frequency_details:
                try:
                    due_day = int(chore.frequency_details)
                    if future_date.day == due_day:
                        upcoming_chores.append({'chore': chore, 'date': future_date, 'days_away': i})
                except ValueError:
                    pass
    
    # Render monthly or weekly view
    calendar_module.setfirstweekday(calendar_module.SUNDAY)

    month_name = calendar_module.month_name[month]

    chores_by_day = {}
    week_dates = None
    chores_by_date = None

    if view == 'monthly':
        # Get calendar with Sunday as first day
        calendar_days = calendar_module.monthcalendar(year, month)

        # Preload completions for the month to avoid repeated DB hits
        import calendar as _cal
        last_day = _cal.monthrange(year, month)[1]
        month_start = datetime(year, month, 1)
        month_end = datetime(year, month, last_day, 23, 59, 59)

        month_completions = Completion.query.filter(
            Completion.completed_at >= month_start,
            Completion.completed_at <= month_end
        ).all()

        # Set of (chore_id, date)
        completed_on = set((c.chore_id, c.completed_at.date()) for c in month_completions)

        for day_row in calendar_days:
            for day in day_row:
                if day == 0:
                    continue
                chores_today = []
                test_date = datetime(year, month, day)
                test_date_str = test_date.strftime('%A')

                for chore in all_chores:
                    # IMPORTANT: Only show chores on or after their start_date
                    if test_date.date() < chore.start_date.date():
                        continue

                    # Determine if this chore has a completion recorded for this date
                    is_completed_for_date = (chore.id, test_date.date()) in completed_on

                    # Single date (one-time) chores
                    if chore.frequency == 'once':
                        if test_date.date() == chore.start_date.date():
                            chores_today.append({'chore': chore, 'completed': is_completed_for_date or chore.completed})

                    # Daily chores
                    elif chore.frequency == 'daily':
                        chores_today.append({'chore': chore, 'completed': is_completed_for_date})

                    # Weekly chores
                    elif chore.frequency == 'weekly' and chore.frequency_details:
                        due_days = [d.strip() for d in chore.frequency_details.split(',')]
                        if test_date_str in due_days:
                            chores_today.append({'chore': chore, 'completed': is_completed_for_date})

                    # Monthly chores (ordinal format)
                    elif chore.frequency == 'monthly' and chore.frequency_details:
                        if isOrdinalDateMatch(test_date, chore.frequency_details):
                            chores_today.append({'chore': chore, 'completed': is_completed_for_date})

                chores_by_day[day] = chores_today

    else:
        # Weekly view: show 7-day window starting from 'start' param or today
        start_str = request.args.get('start')
        if start_str:
            try:
                start_date = datetime.strptime(start_str, '%Y-%m-%d').date()
            except Exception:
                start_date = today.date()
        else:
            start_date = today.date()

        week_dates = [start_date + timedelta(days=i) for i in range(7)]

        # compute prev/next week start strings for navigation
        prev_start = week_dates[0] - timedelta(days=7)
        next_start = week_dates[0] + timedelta(days=7)
        prev_week_start = prev_start.isoformat()
        next_week_start = next_start.isoformat()

        week_start_dt = datetime.combine(week_dates[0], datetime.min.time())
        week_end_dt = datetime.combine(week_dates[-1], datetime.max.time())

        week_completions = Completion.query.filter(
            Completion.completed_at >= week_start_dt,
            Completion.completed_at <= week_end_dt
        ).all()

        completed_on = set((c.chore_id, c.completed_at.date()) for c in week_completions)

        chores_by_date = {}
        for d in week_dates:
            chores_today = []
            test_date = datetime(d.year, d.month, d.day)
            test_date_str = test_date.strftime('%A')

            for chore in all_chores:
                if test_date.date() < chore.start_date.date():
                    continue

                is_completed_for_date = (chore.id, test_date.date()) in completed_on

                if chore.frequency == 'once':
                    if test_date.date() == chore.start_date.date():
                        chores_today.append({'chore': chore, 'completed': is_completed_for_date or chore.completed})
                elif chore.frequency == 'daily':
                    chores_today.append({'chore': chore, 'completed': is_completed_for_date})
                elif chore.frequency == 'weekly' and chore.frequency_details:
                    due_days = [dd.strip() for dd in chore.frequency_details.split(',')]
                    if test_date_str in due_days:
                        chores_today.append({'chore': chore, 'completed': is_completed_for_date})
                elif chore.frequency == 'monthly' and chore.frequency_details:
                    if isOrdinalDateMatch(test_date, chore.frequency_details):
                        chores_today.append({'chore': chore, 'completed': is_completed_for_date})

            chores_by_date[d] = chores_today

    # Navigation
    prev_month = month - 1 if month > 1 else 12
    prev_year = year if month > 1 else year - 1
    next_month = month + 1 if month < 12 else 1
    next_year = year if month < 12 else year + 1
    
    return render_template('calendar.html',
                            year=year,
                            month=month,
                            month_name=month_name,
                            calendar_days=locals().get('calendar_days'),
                            chores_by_day=chores_by_day,
                            week_dates=week_dates,
                            chores_by_date=chores_by_date,
                            prev_week_start=locals().get('prev_week_start'),
                            next_week_start=locals().get('next_week_start'),
                            prev_year=prev_year,
                            prev_month=prev_month,
                            next_year=next_year,
                            next_month=next_month,
                            today=today,
                            overdue_chores=overdue_chores,
                            upcoming_chores=upcoming_chores,
                            view=view)

@app.route('/shutdown', methods=['POST'])
def shutdown():
    # Only shut down on the Pi (Linux), never on your Mac while testing
    if platform.system() == 'Linux':
        # Wait 3 seconds so the "shutting down" page has time to load first
        threading.Timer(
            3, lambda: subprocess.run(['/usr/bin/sudo', '-n', '/usr/sbin/shutdown', '-h', 'now'])
        ).start()
        message = "Shutting down... Wait for the green light to stop blinking before unplugging."
    else:
        message = "Shutdown only works on the Pi. Skipped on this computer."

    return f"""<!DOCTYPE html>
<html><head><meta name="viewport" content="width=device-width, initial-scale=1"><title>Shutting down</title></head>
<body style="background:#111;color:#eee;font-family:sans-serif;display:flex;align-items:center;justify-content:center;height:100vh;margin:0;text-align:center;font-size:1.5rem;padding:1rem;">
<p>{message}</p>
</body></html>"""

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0')