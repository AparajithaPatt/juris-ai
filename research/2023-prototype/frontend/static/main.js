/**
 * Returns the current datetime for the message creation.
 */

let mediaRecorder;
let audioChunks = [];

//functionality for recorder button
document.getElementById('recordButton').addEventListener('click', async function () {
    const button = this;

    if (button.textContent === 'Start Recording') {
        // Start recording
        button.textContent = 'Stop Recording';
        const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        mediaRecorder = new MediaRecorder(stream);
        mediaRecorder.start();

        audioChunks = [];
        mediaRecorder.ondataavailable = event => {
            audioChunks.push(event.data);
        };

        mediaRecorder.onstop = () => {
            const audioBlob = new Blob(audioChunks, { type: 'audio/webm' });
            sendAudioToBackend(audioBlob);
        };
    } else {
        // Stop recording
        button.textContent = 'Start Recording';
        mediaRecorder.stop();
    }
});

//function to send audio to backend for processing
async function sendAudioToBackend(audioBlob) {
    const formData = new FormData();
    formData.append('file', audioBlob, 'recording.webm');

    try {
        console.log("Sending audio to backend...");
        const response = await fetch('http://127.0.0.1:5001/api/transcribe', {
            method: 'POST',
            body: formData,
        });
        console.log("Response received:", response);
        const data = await response.json();
        console.log("Parsed response:", data);
        if (data.transcription) {
            document.getElementById('transcriptionResult').innerText = data.transcription;
            //duct tape solution
            
            showUserMessage(data.transcription);
            $('#msg_input').val('');
            try {
                let botResponse = await sendMessageToServer(data.transcription);
                showBotMessage(botResponse);
            } catch (error) {
                console.error('Error in sending message:', error);
                showBotMessage("There was an error processing your request.");
            }
        } else {
            document.getElementById('transcriptionResult').innerText = `Error: ${data.error}`;
        }
         // Display the QLoRA+RAG-generated response
    } catch (error) {
        console.error('Error:', error);
        document.getElementById('transcriptionResult').innerText = "An error occurred.";
        document.getElementById('responseResult').innerText = "Unable to fetch the response.";
    }
}

function getCurrentTimestamp() {
	return new Date();
}

function sendMessageToServer(userMessage) {
    return fetch('http://127.0.0.1:5000/api/message', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json'
        },
        body: JSON.stringify({ message: userMessage })
    })
    .then(response => response.json())
    .then(data => {
		console.log(data); // Debug line to inspect data
		return data.response;
	})
    .catch(error => console.error('Error:', error));
}

/**
 * Renders a message on the chat screen based on the given arguments.
 * This is called from the `showUserMessage` and `showBotMessage`.
 */
function renderMessageToScreen(args) {
	// local variables
	let displayDate = (args.time || getCurrentTimestamp()).toLocaleString('en-IN', {
		month: 'short',
		day: 'numeric',
		hour: 'numeric',
		minute: 'numeric',
	});
	let messagesContainer = $('.messages');

	// init element
	let message = $(`
	<li class="message ${args.message_side}">
		<div class="avatar"></div>
		<div class="text_wrapper">
			<div class="text">${args.text}</div>
			<div class="timestamp">${displayDate}</div>
		</div>
	</li>
	`);

	// add to parent
	messagesContainer.append(message);

	// animations
	setTimeout(function () {
		message.addClass('appeared');
	}, 0);
	messagesContainer.animate({ scrollTop: messagesContainer.prop('scrollHeight') }, 300);
}

/* Sends a message when the 'Enter' key is pressed.
 */
$(document).ready(function() {
    $('#msg_input').keydown(function(e) {
        // Check for 'Enter' key
        if (e.key === 'Enter') {
            // Prevent default behaviour of enter key
            e.preventDefault();
			// Trigger send button click event
            $('#send_button').click();
        }
    });
});

/**
 * Displays the user message on the chat screen. This is the right side message.
 */
function showUserMessage(message, datetime) {
	renderMessageToScreen({
		text: message,
		time: datetime,
		message_side: 'right',
	});
}

/**
 * Displays the chatbot message on the chat screen. This is the left side message.
 */
function showBotMessage(message, datetime) {
	renderMessageToScreen({
		text: message,
		time: datetime,
		message_side: 'left',
	});
}

/**
 * Get input from user and show it on screen on button click.
 */
$('#send_button').on('click', async function (e) {
    let userMessage = $('#msg_input').val();
    showUserMessage(userMessage);
    $('#msg_input').val('');
    try {
        let botResponse = await sendMessageToServer(userMessage);
        showBotMessage(botResponse);
    } catch (error) {
        console.error('Error in sending message:', error);
        showBotMessage("There was an error processing your request.");
    }
});

/**
 * Returns a random string. Just to specify bot message to the user.
 */
function randomstring(length = 20) {
	let output = '';

	// magic function
	var randomchar = function () {
		var n = Math.floor(Math.random() * 62);
		if (n < 10) return n;
		if (n < 36) return String.fromCharCode(n + 55);
		return String.fromCharCode(n + 61);
	};

	while (output.length < length) output += randomchar();
	return output;
}

/**
 * Set initial bot message to the screen for the user.
 */
$(window).on('load', function () {
	showBotMessage('Hi, Iam JURIS your legal assistant.');
});