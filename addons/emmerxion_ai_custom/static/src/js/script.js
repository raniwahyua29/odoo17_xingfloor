/** @odoo-module **/
import publicWidget from '@web/legacy/js/public/public_widget'

publicWidget.registry.EmmerxionAI = publicWidget.Widget.extend({
    selector: '#chat-widget',
    events: {
        'keydown #chat-input': '_onKeydown',
        'click #chat-send': '_onClick',
    },

    init() {
        this._super(...arguments);
        this.rpc = this.bindService("rpc");
    },
    start() {
        this.chatInput = this.$('#chat-input');
        this.chatMessages = this.$("#chat-messages");
        return this._super.apply(this, arguments);
    },
    _onKeydown: function (ev) {
        if (ev.key === 'Enter') {
            ev.preventDefault();
            const userInput = this.chatInput.val().trim();
            if (userInput) {
                this.addChatMessage("You", userInput);
                this.sendChatMessage(userInput);
                this.chatInput.val('');
            }
        }
    },
    _onClick: function() {
        const userInput = this.chatInput.val().trim();
        if (userInput) {
            this.addChatMessage("You", userInput);
            this.sendChatMessage(userInput);
            this.chatInput.val('');
        }
    },
    addChatMessage: function(sender, message) {
        const messageContainer = document.createElement("div");
        messageContainer.classList.add("chat-message-container");

        const messageHeader = document.createElement("div");
        messageHeader.classList.add("chat-message-header");
        messageHeader.textContent = sender + ":";

        const messageBody = document.createElement("div");
        messageBody.classList.add("chat-message-body");
        messageBody.innerHTML = message;

        messageContainer.appendChild(messageHeader);
        messageContainer.appendChild(messageBody);
        this.chatMessages.append(messageContainer);
        this.chatMessages.scrollTop(this.chatMessages[0].scrollHeight);
    },
    sendChatMessage(message) {
        const loadingElement = this.$("#loading");
        loadingElement.css("display", "block");

        this.rpc("/emmerxion/ai/generate", {
            content: message
        }).then((data) => {
            const chatbotResponse = data[0].text.trim();
            // const chatbotResponse = data.trim();
            this.addChatMessage("Chat AI", chatbotResponse);
            loadingElement.css("display", "none");
        }).catch((error) => {
            console.error(error);
            this.addChatMessage("Chat AI", "Sorry, I was unable to process your request.");
            loadingElement.css("display", "none");
        });
    }
});

export default publicWidget.registry.EmmerxionAI;