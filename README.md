# Amail - AI Email Agent

An autonomous AI-powered email agent that manages your inbox intelligently using Claude AI. Amail automates email classification, response generation, and campaign management while running seamlessly on your system.

## Features

- **Autonomous Email Management**: Automatically process, classify, and respond to emails using AI
- - **Campaign Automation**: Run autonomous email campaigns with intelligent targeting and content generation
  - - **Multi-Interface Support**: Web interface, menubar agent, and command-line interfaces
    - - **Smart Email Tools**: Advanced email reading, filtering, and sending capabilities
      - - **AI-Powered Responses**: Leverage Claude AI for context-aware email responses
        - - **System Integration**: Runs on macOS with launch items support for persistent operation
          - - **Customizable Workflows**: Configure your agent's behavior through system prompts and settings
           
            - ## Architecture
           
            - Amail consists of several key components:
           
            - - **agent.py**: Core agent that processes emails and manages campaigns using Claude AI
              - - **web_agent.py**: Flask-based web interface for remote management and monitoring
                - - **menubar_agent.py**: macOS menubar application for quick access and status monitoring
                  - - **email_tools.py**: Email utilities for IMAP/SMTP operations and message processing
                    - - **templates/**: HTML email templates for campaign messages
                     
                      - ## Prerequisites
                     
                      - - Python 3.8 or higher
                        - - macOS (for menubar integration and launch items)
                          - - Claude API key (from Anthropic)
                            - - AgentMail API key
                              - - Email account with IMAP/SMTP support
                               
                                - ## Installation
                               
                                - 1. Clone the repository:
                                  2. ```bash
                                     git clone https://github.com/MElearns2code/Amail.git
                                     cd Amail
                                     ```

                                     2. Create a virtual environment (recommended):
                                     3. ```bash
                                        python3 -m venv venv
                                        source venv/bin/activate
                                        ```

                                        3. Install dependencies:
                                        4. ```bash
                                           pip install -r requirements.txt
                                           ```

                                           4. Set up environment variables:
                                           5. ```bash
                                              cp .env.example .env
                                              # Edit .env with your API keys and email credentials
                                              ```

                                              5. Configure your `.env` file with:
                                              6.    - `AGENTMAIL_API_KEY`: Your AgentMail API key
                                                    -    - `ANTHROPIC_API_KEY`: Your Claude API key
                                                         -    - Email account credentials (IMAP/SMTP settings)
                                                          
                                                              - ## Usage
                                                          
                                                              - ### Running the Main Agent
                                                          
                                                              - Start the core email agent:
                                                              - ```bash
                                                                python agent.py
                                                                ```

                                                                ### Web Interface

                                                                Launch the web interface for remote monitoring:
                                                                ```bash
                                                                python web_agent.py
                                                                ```
                                                                Access the interface at `http://localhost:5000`

                                                                ### Menubar Agent (macOS)

                                                                Run the menubar application:
                                                                ```bash
                                                                python menubar_agent.py
                                                                ```

                                                                ### Launch on Startup (macOS)

                                                                Add the agent to system login items:
                                                                ```bash
                                                                bash add_to_login_items.sh
                                                                ```

                                                                Remove from startup:
                                                                ```bash
                                                                bash remove_from_login_items.sh
                                                                ```

                                                                ## Dependencies

                                                                - **agentmail**: Email automation framework
                                                                - - **anthropic**: Claude AI API client
                                                                  - - **python-dotenv**: Environment variable management
                                                                    - - **flask**: Web framework for the web interface
                                                                      - - **rumps**: macOS menubar application framework
                                                                       
                                                                        - ## Configuration
                                                                       
                                                                        - Edit your `.env` file to configure:
                                                                       
                                                                        - ```
                                                                          AGENTMAIL_API_KEY=your_api_key_here
                                                                          ANTHROPIC_API_KEY=your_claude_api_key_here
                                                                          MAIL_IMAP_SERVER=imap.gmail.com
                                                                          MAIL_IMAP_PORT=993
                                                                          MAIL_SMTP_SERVER=smtp.gmail.com
                                                                          MAIL_SMTP_PORT=587
                                                                          MAIL_USERNAME=your_email@example.com
                                                                          MAIL_PASSWORD=your_app_password
                                                                          ```

                                                                          Customize the agent's behavior by modifying the `SYSTEM_PROMPT` in `agent.py` to define how it should handle emails and campaigns.

                                                                          ## Project Structure

                                                                          ```
                                                                          Amail/
                                                                          ├── agent.py              # Main email agent with autonomous capabilities
                                                                          ├── web_agent.py          # Flask web interface
                                                                          ├── menubar_agent.py      # macOS menubar application
                                                                          ├── email_tools.py        # Email utilities and IMAP/SMTP handlers
                                                                          ├── requirements.txt      # Python dependencies
                                                                          ├── .env.example          # Example environment configuration
                                                                          ├── launch.sh             # Launch script
                                                                          ├── add_to_login_items.sh # macOS startup script
                                                                          ├── remove_from_login_items.sh # Remove from startup script
                                                                          └── templates/            # Email templates for campaigns
                                                                          ```

                                                                          ## API Integration

                                                                          Amail integrates with:

                                                                          - **Claude AI API**: For intelligent email processing and response generation
                                                                          - - **AgentMail API**: For email automation and campaign management
                                                                            - - **IMAP/SMTP**: Standard email protocols for inbox access
                                                                             
                                                                              - ## Development
                                                                             
                                                                              - To contribute or extend Amail:
                                                                             
                                                                              - 1. Fork the repository
                                                                                2. 2. Create a feature branch
                                                                                   3. 3. Make your changes
                                                                                      4. 4. Test thoroughly
                                                                                         5. 5. Submit a pull request
                                                                                           
                                                                                            6. ## Troubleshooting
                                                                                           
                                                                                            7. **Issue**: Emails not being processed
                                                                                            8. - Check that your API keys are correctly set in `.env`
                                                                                               - - Verify IMAP/SMTP credentials and settings
                                                                                                 - - Ensure the agent is running: `ps aux | grep agent.py`
                                                                                                  
                                                                                                   - **Issue**: Web interface not accessible
                                                                                                   - - Verify Flask is installed: `pip install flask`
                                                                                                     - - Check port 5000 is not in use: `lsof -i :5000`
                                                                                                       - - Try running on a different port by modifying `web_agent.py`
                                                                                                        
                                                                                                         - **Issue**: macOS launch item issues
                                                                                                         - - Ensure scripts have execute permissions: `chmod +x *.sh`
                                                                                                           - - Verify the path to Python in launch scripts
                                                                                                            
                                                                                                             - ## Security
                                                                                                            
                                                                                                             - - Never commit your `.env` file with real credentials
                                                                                                               - - Use app-specific passwords for email accounts
                                                                                                                 - - Rotate API keys regularly
                                                                                                                   - - Be cautious when configuring autonomous campaigns
                                                                                                                     - - Review the system prompt to ensure appropriate email handling
                                                                                                                      
                                                                                                                       - ## License
                                                                                                                      
                                                                                                                       - This project is released as-is for educational and personal use.
                                                                                                                      
                                                                                                                       - ## Contributing
                                                                                                                      
                                                                                                                       - Contributions are welcome! Please feel free to submit issues and pull requests to help improve Amail.
                                                                                                                      
                                                                                                                       - ## Support
                                                                                                                      
                                                                                                                       - For issues, questions, or suggestions, please open an issue on the GitHub repository.
                                                                                                                      
                                                                                                                       - ---
                                                                                                                       
                                                                                                                       **Note**: This is an AI email agent that operates autonomously. Use responsibly and ensure compliance with email service providers' terms of service and applicable regulations regarding automated email operations.
                                                                                                                       
