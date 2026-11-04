from django.shortcuts import render

from django.shortcuts import render


def chat_home(request):
    return render(request, "chatbot/index.html")