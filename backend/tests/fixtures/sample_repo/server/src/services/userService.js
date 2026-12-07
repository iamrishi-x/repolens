const userRepository = require('../repositories/userRepository')

async function listUsers() { return userRepository.findAll() }
async function createUser(data) { return userRepository.insert(data) }

module.exports = { listUsers, createUser }
