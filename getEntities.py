import requests
import math
import json
from threading import Thread


class CustomThread(Thread):
    def __init__(self):
        Thread.__init__(self)
        self.value = None
        self.header = None
        self.endpoint = 'https://edgeapi.marchex.io/marketingedge/v5/api/'

    def run(self):
        self.value = collectEntities(self.header, self.endpoint)


def useThreadsToCollectEntities(header):
    # Capitalization in the Endpoints list must exactly match the capitalization in the API URLs
    Endpoints = ['GroupOwners', 'Groups', 'numbers', 'numberpools', 'billinggroups']
    Data = {'endpoints': Endpoints, 'threads': {}, 'entities': {}}

    for endpoint in Data['endpoints']:
        Data['threads'][endpoint] = CustomThread()
        Data['threads'][endpoint].endpoint += endpoint
        Data['threads'][endpoint].header = header
        Data['threads'][endpoint].start()

    for endpoint in Data['endpoints']:
        Data['threads'][endpoint].join()
        Data['entities'][endpoint] = Data['threads'][endpoint].value

    return Data['entities']


def collectEntities(header, url='Not Set'):
    endpointName = url[url.rfind('/') + 1:]
    # These endpoints don't use pagination. Get 'em & return the first result.
    if endpointName == 'billinggroups' or endpointName == 'GroupTypes' or endpointName == 'datastore' or endpointName == 'keywordslists' or endpointName == 'calltags':
        response = requests.get(url, headers=header)
        if response.status_code != 200:
            print('Error retrieving first page for ' + endpointName + ' due to: ' + str(response.text) + '.')
            return {}
        return json.loads(response.text)

    # Otherwise our endpoint is paginated. Store the first page of results in our Entities to Return.
    response = requests.get(url + '?pageSize=10000', headers=header)
    if response.status_code != 200:
        print('Error retrieving first page for ' + endpointName + ' due to: ' + str(response.text) + '.')
        return {}
    responseText = json.loads(response.text)
    Entities = responseText['results']

    # Calculate how many pages exist and...
    paging = responseText['paging']
    numPages = math.ceil(paging['total'] / paging['pageSize'])
    if numPages > 1:
        print(endpointName + ' has ' + str(numPages) + ' pages and ' + str(paging['total']) + ' records.')
    # ...add 'em to the Entities we're returning.
    i = 1
    while i <= numPages:
        i += 1
        urlNextPage = url + '?pageSize=10000&pageNumber=' + str(i)
        response = requests.get(urlNextPage, headers=header)
        if response.status_code != 200:
            print('Error retrieving page ' + str(i) + ' from ' + endpointName + ' due to: ' + str(response.text) + '.')
            continue
        Entities.extend(json.loads(response.text)['results'])
    return Entities
