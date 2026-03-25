-- Specification for a command-line Python Quiz App

-- Overall Despcription
    Here is basically what the app does:
    - it lets the user create or login with password and username 
    - it reads questions from a JSON file
    - it quizes users with the questions
    - it tracks scores and performance statistics securely
    - it allows users to provide feedback to the questions
    - it stores the feedback for future quiz selections
    - it has a special feature/rule for lifelines
    - for every multiple choice questions the user gets a lifeline option
    - the lifeline is the app removing 2 of the wrong options
    - so the user has to choose between only two options

-- App Example
    Here is how using the app will look like:
    - The user runs python quiz.py
    - The app asks for either login or sign up
    - If sign up is selected, the app prompts the user for their new username and password
    - then the app asks for either login or new sign up
    - if login is selected at any time, it asks the user for the username and password
    - If incorrect, the app asks for the username and password again
    - If correct, the app greets the user
    - It asks the user how many questions they want
    - Then it randomly select that amount of questions from the JSON question bank
    - It asks a question one at a time
    - It stores the user answers and checks validity in the background
    - When user answers the last question the app gives him the statistics on how he did
    - Then it asks him how many more questions does the user answer
    - If 0, stop the app
    - If its higher than 0, repeat the process from before

-- Data Format
    Here is how 5 sample questions for the app would look like:
    {
        "questions": [
            {
            "question": "What keyword is used to define a function in Python?",
            "type": "multiple_choice",
            "options": ["func", "define", "def", "function"],
            "answer": "def",
            "category": "Python Basics"
            },
            {
            "question": "A list in Python is immutable.",
            "type": "true_false",
            "answer": "false",
            "category": "Data Structures"
            },
            {
            "question": "What is Python named after?",
            "type": "multiple_choice",
            "options": ["mouse", "snake", "Kobe Bryant", "crocodile"],
            "answer": "snake",
            "category": "Python Basics"
            },
            {
            "question": "Is every Pyhton tuple a dictionary at the same time?",
            "type": "true_false",
            "answer": "false",
            "category": "Data Structures"
            },
            {
            "question": "What built-in function returns the number of items in a list?",
            "type": "short_answer",
            "answer": "len",
            "category": "Python Basics"
            }
        ]
    }

-- File Structure
    Here are the files needed for this app:
    - quiz.py (a python quiz app, running the whole thing)
    - questions.json (a json app storing the questions) 
    - users.db (a database of users logins and passwords stored in a db file)
    - scores.dat (a binary file storing all the performance statistics of a user)
    If needed, more files can be added

-- Error Handling
    Here are the ways a couple fo the error cases should be handled
    Note that if an error case isn't specified here, it should be handled as similar cases to it are usually handled
    - If user selects an answer that isn't an option -> tell the user that his answer isn't an option and ask the same question again
    - When signing up, if username already exists, dont allow the new user to create an account with it, isntead tell them that a different username is required
    - If user doesn't like any questions, tell the user that there are currently no questions that match their profile
    - After the last question, if the users selects an insensibile number of questions (negative or non whole), tell the user that that number isnt possible and ask them again how many questions they want)

-- Required Features
    Here are the required features of this App:
    - A local login system that prompts users for a username and password (or allows them to enter a new username and password). The passwords should not be easily discoverable.
    - A score history file that tracks performance and other useful statistics over time for each user. This file should not be human-readable and should be relatively secure. (This means someone could look at the file and perhaps find out usernames but not passwords or scores.)
    - Users should somehow be able to provide feedback on whether they like a question or not, and this should inform what questions they get next.
    - The questions should exist in their own human-readable .json file so that they can be easily modified.
    - A feature that allows user to have to choose between only 2 options instead of 4 (a lifeline). Every single multiple choice question should have this feature. The only answers that stay when a lifeline is used is the correct answer and a randomly selected wrong answer

-- Acceptance Criteria
    Here are the criteria which should be checked before the game is considered "done":
    - Running the app with an empty question bank prints a friendly error and exits
    - Once created, the usernames and passwords are stored securely and can be used in future login attempts
    - App allows user to enter a number of questions they want to be asked
    - After last question, app prompts user to say how many more questions do they want
    - If the user wants 0 questions, the app prints the user's statistics
    - After printing statistics, the app stops running
    - The passwords and statistics aren't humanly readable (they are encrypted)
    - The app greets the user after login