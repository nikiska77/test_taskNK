# Nebius Computer Use Demo

``` Project structure 

trt_intrnshp_project_NK/
│
├── buggy_website/              # WEB site example
│   ├── index.html
│   ├── script.js
│   └── style.css
│
├── computer_use_demo/         # Agent and components 
│   ├── tools/                 # Tools used by agent
│   ├── __init__.py
│   ├── loop.py                # Main loop with Nebius API
│   ├── streamlit.py           # Streamlit Interface
│   └── requirements.txt
│
├── Deliverables/              # Docs and work proofs
│   ├── prompt.rtf
│   └── proof_of_success-*.png  
│
├── image/
├── tests/
├── .env
├── .env.local
├── .gitignore
└── README.md 
```
You'll need to pass in Nebius API key 

### Setup and launch 
1. Clone repository
```
git clone <URL проекта>
cd trt_intrnshp_project_NK
```
2. Setup virtual environment 
``` 
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
```
3. Install requirements
```bush
pip install -r computer_use_demo/requirements.txt
```
Make sure you have Python 3.11 or higher.

4. Создайте .env файл
Создайте файл .env в корне проекта со следующими переменными:
```python
NEBIUS_API_KEY=your_nebius_key
BASE_URL=https://api.studio.nebius.com/v1/
```
5. Agent launch
```python
PYTHONPATH=. streamlit run computer_use_demo/streamlit.py
```
You need to open browser at local url http://localhost:8501

In the browser window you will need to choose Nebius and enter your valid Nebius key.

### **Tools examples:**
All the tools are located in the computer_use_demo/tools/ folder and include:

**FetchWebpageTool** – site fetching by url
**BashTool** - bash commands
**ComputerTool** - computer commands 

To check the agent's work with a buggy site an example of the site was created
```commandline
buggy_website
```
To launch the buggy site locally you should run the following command in terminal from the buggy_website folder:
```bush
 python3 -m http.server 8000
```
When the site is launched you can ask the agent to check the site using the following prompt:
```markdown
"""Analyze the web page at http://localhost:8000 for bugs. Steps:\
1. Fetch page content using fetch_webpage\
2. Identify 1 visual and 1 functional bug\
3. Return findings in JSON format with fixes\
\
Expected format:\
```json\
\{\
    "bugs": [\
        \{\
            "type": "visual|functional",\
            "description": "Bug description",\
            "fix": "How to fix it"\
        \}\
    ]\
\}\
```"""}
```
Examples of the successful work of the agent are located in the Deliverables folder. You can see 3 screenshots of the agent's work.

### 1. **Adaptation Process:** Explain your thought process for adapting the `computer-use-demo` script for the Nebius AI API. What were the main challenges?
I thought that if I need to change the provider I need to process somehow all the tools. It was actually the main challenge for me, because Nebius does not support auto choosing of the tools. So, first of all I needed to create a kind of registry of the tools that will be available for the Nebius model. And secondly, all the tools are needed to be created manually. I decided to create class for each tool showing all the params as Nebius requires. I decided to use LLM call so that model identified itseld if there is a need to call some tool or not. 


### 2. **Evaluation:** Imagine you were building this AI agent for real-world use. How would you measure its performance and quality? Describe at least two key metrics.
I would evaluate the success rate of the agent - how many tasks it handles successfully. The less there is a need for manual handling the better.
Latency and cost per task is also crucial for such agent.