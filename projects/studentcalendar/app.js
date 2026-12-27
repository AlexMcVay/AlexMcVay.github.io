$(document).ready(function() {

  // Everything is saved in this browser only
  function load(key, fallback) {
    try { return JSON.parse(localStorage.getItem(key)) || fallback; } catch (e) { return fallback; }
  }
  function save(key, value) {
    try { localStorage.setItem(key, JSON.stringify(value)); } catch (e) { /* storage is blocked */ }
  }
  var schedule = load("planner-schedule", []);
  var todoList = load("planner-todos", []);

  // Calendar initialization
  var calendarEl = document.getElementById('calendar');
  var calendar = new FullCalendar.Calendar(calendarEl, {
    initialView: 'dayGridMonth',
    headerToolbar: { left: 'title', center: '', right: 'today prev,next' },
    height: 'auto'
  });
  calendar.render();
  schedule.forEach(function(event) { calendar.addEvent(event); });

  // Cycle through month, week and list views
  var views = ['dayGridMonth', 'timeGridWeek', 'listMonth'];
  $("#changeViewBtn").click(function() {
    calendar.changeView(views[(views.indexOf(calendar.view.type) + 1) % views.length]);
  });

  $("#notes-textarea").val(load("planner-notes", "")).on("input", function() {
    save("planner-notes", this.value);
  });

  // Function to add an event to FullCalendar
  function addEventToCalendar(event) {
    calendar.addEvent(event);
  }

  // Function to add an event to the schedule and FullCalendar
  function addScheduleEvent(title, startTime, endTime, weeklyRecurrence) {
    var event = { title: title, start: startTime, allDay: false };
    if (weeklyRecurrence !== "0") {
      // Repeat every week on that day, from the chosen date on (Sunday is 0 in FullCalendar)
      event = {
        title: title,
        startTime: startTime.split("T")[1],
        startRecur: startTime.split("T")[0],
        daysOfWeek: [parseInt(weeklyRecurrence) % 7]
      };
    }

    // Call the function to add the event to FullCalendar
    addEventToCalendar(event);

    // Update the schedule array
    schedule.push(event);
    window.support?.milestone({ title: "Your week is taking shape", text: "This planner is free. If it helps, you can leave a tip. It goes to me, Alex, and helps me keep building.", after: 5 });
    save("planner-schedule", schedule);
  }

  // Function to add To-Do item (replace with modal or form)
  function addTodoItem(text) {
    todoList.push({
      text: text,
      done: false
    });
    save("planner-todos", todoList);
    updateTodoList();
  }

  // Function to update To-Do list UI
  function updateTodoList() {
    $("#todo-list").empty();
    todoList.forEach(function(item, index) {
      var className = item.done ? "form-check-label text-decoration-line-through" : "form-check-label";
      var box = $("<input class='form-check-input' type='checkbox'>").attr("id", "todo-" + index).prop("checked", item.done);
      var label = $("<label>").addClass(className).attr("for", "todo-" + index).text(item.text);
      $("<li>").append($("<div class='form-check'>").append(box, label)).appendTo("#todo-list");
    });

    // Add event listener to checkboxes
    $(".form-check-input").change(function() {
      var index = $(this).attr("id").substring(5);
      todoList[index].done = $(this).prop("checked");
      save("planner-todos", todoList);
      updateTodoList();
    });
  }

  updateTodoList();

  // Add event listener to the "Add Schedule" button
  $("#add-schedule-btn").click(function() {
    var title = $("#event-title").val();
    var date = $("#event-date").val();
    var time = $("#event-time").val();
    var weeklyRecurrence = $("#weeklyreccurrence").val();

    // Validate input fields
    if (!title || !date || !time) {
      alert("Please fill in all fields");
      return;
    }

    // Call the function to add the event to the schedule and FullCalendar
    addScheduleEvent(title, date + "T" + time, null, weeklyRecurrence);

    // Clear input fields
    $("#event-title").val("");
    $("#event-date").val("");
    $("#event-time").val("");
    $("#weeklyreccurrence").val("0");
  });

  // Add event listener to the "Add To-Do" button
  $("#add-todo-btn").click(function() {
    var todo = $("#todo-input").val();

    // Validate input field
    if (!todo) {
      alert("Please enter a task");
      return;
    }

    // Call the function to add the to-do item to the list
    addTodoItem(todo);

    // Clear input field
    $("#todo-input").val("");
  });
});
