# 🧠 AI Quiz Platform

An intelligent quiz generation platform powered by Google's Gemini AI. Create custom quizzes on any topic with multiple-choice questions generated automatically.

## ✨ Features

- **AI-Powered Quiz Generation**: Uses Google Gemini AI to create relevant, high-quality quiz questions
- **Custom Topics**: Generate quizzes on any subject you can think of
- **Multiple Choice Questions**: Each question comes with 4 options
- **Instant Results**: Get immediate feedback with detailed answer review
- **Responsive Design**: Works great on desktop and mobile devices
- **Error Handling**: Robust error handling and validation for reliable performance

## 🚀 Quick Start

### Prerequisites

- Python 3.8 or higher
- A Google Gemini API key (free at [Google AI Studio](https://makersuite.google.com/app/apikey))

### Installation

1. **Clone or download this repository**
   ```bash
   cd AI_Quiz_Platform
   ```

2. **Run the setup script**
   ```bash
   python setup.py
   ```
   This will:
   - Check your Python version
   - Install all required dependencies
   - Create a `.env` file template

3. **Add your API key**
   - Open the `.env` file in a text editor
   - Replace `your_api_key_here` with your actual Gemini API key:
   ```
   GEMINI_API_KEY=your_actual_api_key_here
   ```

4. **Test the setup**
   ```bash
   python test_api.py
   ```

5. **Run the application**
   ```bash
   python app.py
   ```

6. **Open your browser** and go to `http://localhost:5000`

## 📋 Manual Setup (Alternative)

If you prefer to set up manually:

```bash
# Install dependencies
pip install -r requirements.txt

# Create .env file
echo "GEMINI_API_KEY=your_api_key_here" > .env

# Test API
python test_api.py

# Run app
python app.py
```

## 🎯 How to Use

1. **Enter a Topic**: Type any subject you want to create a quiz about
   - Examples: "World War II", "Python Programming", "Solar System", "Cooking"

2. **Choose Question Count**: Select how many questions you want (1-20)

3. **Generate Quiz**: Click "Generate Quiz!" and wait for AI to create your questions

4. **Take the Quiz**: Answer all multiple-choice questions

5. **View Results**: See your score and review correct answers

## 🔧 Project Structure

```
AI_Quiz_Platform/
├── app.py                 # Main Flask application
├── test_api.py           # API testing script
├── setup.py              # Automated setup script
├── requirements.txt      # Python dependencies
├── .env                  # Environment variables (API key)
├── README.md             # This file
├── templates/            # HTML templates
│   ├── index.html        # Home page
│   ├── quiz.html         # Quiz page
│   └── result.html       # Results page
├── static/               # CSS styles
│   └── style.css         # Main stylesheet
└── venv/                 # Virtual environment (if using)
```

## 🛠️ Technical Details

### Dependencies

- **Flask 3.0.0**: Web framework
- **google-generativeai 0.3.2**: Gemini AI SDK
- **python-dotenv 1.0.0**: Environment variable management

### API Configuration

The app uses Google's Gemini 1.5 Flash model for quiz generation. The model is configured to:
- Generate exactly the requested number of questions
- Create 4 multiple-choice options per question
- Ensure correct answers match exactly one of the options
- Return responses in clean JSON format

### Error Handling

The application includes comprehensive error handling for:
- Invalid API keys
- Network connectivity issues
- Malformed AI responses
- JSON parsing errors
- Invalid user input

## 🔍 Troubleshooting

### Common Issues

**"GEMINI_API_KEY not found"**
- Make sure your `.env` file exists and contains your API key
- Ensure there are no quotes around the API key in the `.env` file

**"Could not generate quiz"**
- Check your internet connection
- Verify your API key is valid and has quota remaining
- Try a different topic or fewer questions

**JSON parsing errors**
- The AI sometimes returns formatted text instead of pure JSON
- The app includes cleaning functions to handle most cases
- Try running the test script: `python test_api.py`

**Flask not starting**
- Make sure you've installed all dependencies: `pip install -r requirements.txt`
- Check if port 5000 is already in use
- Try running with a different port: modify `app.run(debug=True, port=5001)` in app.py

### Getting Help

1. **Run the test script**: `python test_api.py` to diagnose issues
2. **Check the console**: Look for detailed error messages in the terminal
3. **Verify setup**: Re-run `python setup.py` to ensure everything is configured

## 📝 API Key Setup

### Getting a Gemini API Key

1. Go to [Google AI Studio](https://makersuite.google.com/app/apikey)
2. Sign in with your Google account
3. Click "Create API Key"
4. Copy the generated key
5. Paste it in your `.env` file

### Free Tier Limits

The free tier includes:
- 60 requests per minute
- 1,500 requests per day
- Rate limiting may apply

## 🎨 Customization

### Changing the UI

Edit the files in the `templates/` and `static/` directories:
- `templates/index.html`: Home page layout
- `templates/quiz.html`: Quiz display
- `templates/result.html`: Results page
- `static/style.css`: All styling

### Modifying Quiz Generation

Edit the `generate_quiz()` function in `app.py` to:
- Change the AI prompt
- Modify question validation
- Adjust response parsing

## 📚 Learning Resources

- [Flask Documentation](https://flask.palletsprojects.com/)
- [Google Gemini AI Documentation](https://ai.google.dev/docs)
- [Python dotenv Documentation](https://python-dotenv.readthedocs.io/)

## 🤝 Contributing

Feel free to fork this project and make improvements! Some ideas:
- Add different question types (true/false, fill-in-the-blank)
- Implement user accounts and quiz history
- Add timer functionality
- Create difficulty levels
- Export quiz results to PDF

## 📄 License

This project is open source and available under the MIT License.

## 🆘 Support

If you encounter any issues or have questions:
1. Check the troubleshooting section above
2. Run the test script to diagnose problems
3. Review the console output for error messages

---

**Happy Quiz Creating! 🎉**